"""使用虚构数据检查 SoloSales 客户端对真实 Chat API 响应的兼容性。"""

from __future__ import annotations

import argparse
import json
import os
import socket
import subprocess
import threading
import time
from pathlib import Path

from fastapi.testclient import TestClient

from src.customer_service.api.chat import create_chat_router
from src.customer_service.concurrency.queue import InMemoryTaskQueue
from src.customer_service.concurrency.task_store import InMemoryTaskStore
from src.customer_service.service.customer_agent import CustomerAgent

# 在独立 Node 进程执行宿主工作树中的客户端，不修改宿主代码或加载宿主密钥。
NODE_CHECK = r"""
const fs = require('node:fs');
const path = require('node:path');
const root = process.argv[1];
const ts = require(path.join(root, 'node_modules/typescript/lib/typescript.js'));
const file = path.join(root, 'src/server/services/ai-customer-client.ts');
const source = fs.readFileSync(file, 'utf8');
const compiled = ts.transpileModule(source, {compilerOptions: {
  module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022
}}).outputText;
const output = {};
new Function('require', 'exports', compiled)(
  name => name === 'server-only' ? {} : require(name), output
);
async function run() {
  const cases = JSON.parse(process.env.P0_TEST_RESPONSES);
  const baseUrl = process.env.P0_TEST_HTTP_URL;
  const observations = {};
  for (const [name, injected] of Object.entries(cases)) {
    let payload = injected;
    let httpVerified = false;
    const result = await output.callAiCustomerService({
      message: name === 'rule' ? '你好' : 'brand story',
      tenantId: 'p0-test', context: {}, locale: 'zh-CN',
      config: {enabled:true,baseUrl:baseUrl || 'http://127.0.0.1',
               serviceToken:'p0-test-token',hmacSecret:'test',timeoutMs:5000},
      fetcher: async (...args) => {
        if (!baseUrl) return {ok:true,json:async () => payload};
        const response = await fetch(...args);
        if (!response.ok) throw new Error('HTTP check failed');
        payload = await response.clone().json();
        httpVerified = true;
        return response;
      }
    });
    observations[name] = {
      fallback: result.fallback, mode: result.data.answer_mode,
      server_mode: payload.data.answer_mode,
      http_verified: httpVerified,
      task_id_preserved: !!payload.data.task_id && result.data.task_id === payload.data.task_id
    };
  }
  process.stdout.write(JSON.stringify(observations));
}
run().catch(() => { process.stderr.write('SoloSales client execution failed'); process.exit(2); });
"""


def main() -> int:
    """输出不含消息内容和任务 ID 的兼容结果；不兼容时返回非零。"""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("solosales_root", type=Path, help="SoloSales 工作树路径")
    parser.add_argument("--http", action="store_true", help="使用本机真实 HTTP 连接")
    args = parser.parse_args()
    root = args.solosales_root.resolve(strict=True)
    store = InMemoryTaskStore()
    queue = InMemoryTaskQueue(store=store, max_global_queue_size=10, max_tenant_queue_size=10)
    app = create_chat_router(agent=CustomerAgent(), task_queue=queue)
    app.state.service_token = "p0-test-token"
    client = TestClient(app)
    responses = {}
    for name, message in (("rule", "你好"), ("queued", "brand story")):
        response = client.post(
            "/v1/chat", headers={"Authorization": "Bearer p0-test-token"},
            json={"tenant_id": "p0-test", "message": message},
        )
        response.raise_for_status()
        responses[name] = response.json()
    if responses["rule"]["data"]["answer_mode"] != "rule":
        raise RuntimeError("rule test did not reach the expected branch")
    if responses["queued"]["data"]["answer_mode"] != "queued":
        raise RuntimeError("queue test did not reach the expected branch")
    server = None
    thread = None
    listener = None
    env = {**os.environ, "P0_TEST_RESPONSES": json.dumps(responses)}
    try:
        if args.http:
            import uvicorn

            # 操作系统分配本机端口，测试结束时关闭监听与服务线程。
            listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            listener.bind(("127.0.0.1", 0))
            listener.listen(128)
            env["P0_TEST_HTTP_URL"] = f"http://127.0.0.1:{listener.getsockname()[1]}"
            server = uvicorn.Server(uvicorn.Config(app, log_level="critical", access_log=False))
            thread = threading.Thread(
                target=server.run, kwargs={"sockets": [listener]}, daemon=True
            )
            thread.start()
            deadline = time.monotonic() + 10
            while not server.started and thread.is_alive() and time.monotonic() < deadline:
                time.sleep(0.05)
            if not server.started:
                raise RuntimeError("local test server failed to start")
        else:
            env.pop("P0_TEST_HTTP_URL", None)
        run = subprocess.run(
            ["node", "-e", NODE_CHECK, str(root)], env=env,
            capture_output=True, text=True, check=True, timeout=30,
        )
    finally:
        if server is not None:
            server.should_exit = True
        if thread is not None:
            thread.join(timeout=10)
        if listener is not None:
            listener.close()
    result = json.loads(run.stdout)
    print(json.dumps(result, ensure_ascii=False))
    compatible = (
        not result["rule"]["fallback"]
        and result["rule"]["server_mode"] == "rule"
        and result["rule"]["mode"] == "rule"
        and not result["queued"]["fallback"]
        and result["queued"]["server_mode"] == "queued"
        and result["queued"]["mode"] == "queued"
        and result["queued"]["task_id_preserved"]
        and (not args.http or all(item["http_verified"] for item in result.values()))
    )
    return 0 if compatible else 1


if __name__ == "__main__":
    raise SystemExit(main())
