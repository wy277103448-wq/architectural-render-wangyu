```mermaid
---
title: 建筑效果图生成器-wangyu
---
flowchart LR
    A[SU 建筑模型] --> B["读取 SU 保存的机位<br/>Blender 渲染阴天底图"]
    C[风格参考图] --> D["Codex 分析参考图<br/>提取光影、色调和材质"]
    B --> E["Codex 对照底图和参考图<br/>生成九字段提示词并校验"]
    D --> E
    E --> F["底图 + 参考图 + 提示词<br/>交给 RunningHub"]
    F -->|确认报价后生成| G["自动下载建筑效果图<br/>对照底图复核"]
    classDef model fill:#E3F4ED,stroke:#76BCA8,color:#087562
    classDef styleRef fill:#FFF0DF,stroke:#E2AC7F,color:#934114
    classDef merge fill:#13374A,stroke:#13374A,color:#FFFFFF
    class A,B,G model
    class C,D styleRef
    class E merge
```
