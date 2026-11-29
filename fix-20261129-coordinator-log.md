# 镜像平台修正 2026-11-29 — 协调人日志

## 已收：范围审计（worker 3/4，e002e281，14:41 UTC）
- 结论：403e15b 没有超出 CNB 范围。GitLab 拉取（pull.gitlab 逐条 0 差异）、Quark 直链渲染（模板逐字相同）、旧静态 CNB 兼容保留、密码门逐字相同、列表/搜索/详情其他渲染未动。**无需恢复。**
- 未覆盖：加密 blob 明文层（审计员未用密码解密）。待办：协调人做解密抽查（2–3 条旧迁移项核 quark 与原地址一致、arches 与旧 cnb 键一致；1 条新增项核按需描述）。
- 空间审计：本地无源码。6 个复核点交协调人用 artifact 工具核对，重点第 3 点：**空间是 client-only、无 Vercel 反代，直连 packager 会撞 CORS（packager 无 CORS 头、OPTIONS 501），空间 CNB 打包按钮可能点不动**。已追加给打包诊断子代理（e8a127a8），要求把 CORS 支持做到 server 补丁里并验证预检。

## 已收：详情数据 enrichment（worker 1/4，0dca6c79，14:45 UTC）
- 产出 ~/workspace/image-platform/enrichment.json，64 条，JSON 校验通过；协调人已抽查（gitlabCe/agentes/alpine 三条内容正常，分类分布与汇报一致）。18 条已核实地址（11 条 NAS docker ps 当日实测 + 7 条 MEMORY.md 部署记录、note 标明未做本次实测），46 条 null 待核实。b18c50e5 盘点输出未找到，非 NAS 部分只认 MEMORY.md 既有记录。
- 注意：gitlabCe 描述里写“约 3.71GB”——与大小实测交叉核对时留意（以 sizes.json 为准）。

## 已收：镜像大小实测（worker 2/4，5608fd38，14:46 UTC）
- 产出 ~/workspace/image-platform/sizes.json，64 条全量，CNB 侧 0 失败、无双 null，18 条单架构。协调人已抽查验证（agentes/gitlabCe/alpine/dockerWechat 四条数字与汇报一致）。
- **关键纠正：agentes 实测 amd64 863.2MB、arm64 857.4MB，ac 说的约 636MB 小了约 227MB**——页面按实测显示，不用 636MB。两次独立测量一致。
- 最大：dockerWechatSogouPinyin 3.24GB、aiPanel 2.58GB、gitlabCe 1.40/1.34GB、worktools 1.39GB、chrome 1.19/1.16GB、chromium 1.10/1.06GB、difyApi 897MB。口径：manifest layers 求和，不含 config。
- GHCR 交叉核对未完成：匿名 token 全部 403 DENIED（命名空间不允许匿名拉取），本机 gh 未登录。CNB 数据不受影响；交叉核对可由协调人用 keys 仓库的 GitHub PAT 后补。

## 进行中
- 1/4 enrichment 数据（0dca6c79）：running
- 2/4 镜像大小实测（5608fd38）：running
- 4/4 打包诊断+进度（e8a127a8）：running（已追加 CORS 一项）

## 待做（四路齐后）
- 合并 sizes + enrichment 进清单/详情；改 site/index.html（状态显示重做：点击计时不重置、stage/进度/预计时间、失败重试；大小展示；详情丰富化）；空间 artifact.edit 同步改；解密抽查；端到端验证（alpine + 大镜像）；Opus 评审简报；CNB 归档。
