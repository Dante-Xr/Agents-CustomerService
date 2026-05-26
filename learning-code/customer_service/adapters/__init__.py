"""
开发日期：2026-05-26
版本号：v0.1.0
关联任务：阶段 6 - 宿主站知识库 Adapter
功能变化：
1. 新增 adapters 学习镜像包。
2. 解释 Adapter 层如何隔离宿主站差异。

学习说明：
Adapter 的作用是把外部系统的接口转换成本服务内部统一可用的接口。
这样 CustomerService 不需要知道 SoloSales 具体响应结构，只依赖 HostKnowledgeAdapter 协议。
"""