# image-platform

Docker 镜像分发平台：GitHub Actions 编排，CNB 镜像仓库做国内分发（主），GitLab 镜像仓库做备份，ghcr.io 做镜像。

## 镜像地址

| 仓库 | 用途 | 地址格式 |
|---|---|---|
| CNB（主，国内快） | 对外拉取 | `docker.cnb.cool/bin_404/image-platform/<镜像>:<版本>` |
| GitLab（备份） | 备份 | `146.235.207.70:55592/root/image-platform/<镜像>:<版本>`（经 frp 直连圣何塞 VPS，绕开 Cloudflare 100MB 限制；明文 HTTP，拉取需 insecure-registry） |
| ghcr.io（镜像） | 镜像 | `ghcr.io/zachchan/image-platform/<镜像>:<版本>` |

## 已发布镜像

见 `site/images.json`（由流水线每次运行自动重新生成）。当前首版：frpc 0.69.1。

## 流水线

- `sync-image.yml`（Phase 1）：从 Docker Hub 同步官方镜像到三个仓库（skopeo copy --all，多架构）。手动触发。
- `build-image.yml`（Phase 2）：从源码构建镜像（amd64 + arm64 原生矩阵 + manifest 合并），推送到三个仓库。
- `preview.yml`（Phase 3）：用 Vercel CLI 部署镜像平台页面 + `images.json` 清单（preview 部署）。

## 密钥（GitHub Secrets）

- `DOCKERHUB_TOKEN`：Docker Hub 令牌（登录用，避免匿名拉取 429）。
- `CNB_TOKEN`：CNB 组织令牌（登录 docker.cnb.cool，用户 `cnb`）。
- `GITLAB_DEPLOY_TOKEN`：GitLab 部署令牌（用户 `image-platform-deploy`，read_registry + write_registry）。
- `VERCEL_TOKEN` / `VERCEL_ORG_ID` / `VERCEL_PROJECT_ID`：Vercel CLI 部署用。

## 本地验证（无 GitHub 时）

在有 Docker 的机器（如 NAS）上手动同步并验证：

```sh
docker login docker.cnb.cool -u cnb
docker tag snowdreamtech/frpc:0.69.1 docker.cnb.cool/bin_404/image-platform/frpc:0.69.1
docker push docker.cnb.cool/bin_404/image-platform/frpc:0.69.1
docker rmi docker.cnb.cool/bin_404/image-platform/frpc:0.69.1
docker pull docker.cnb.cool/bin_404/image-platform/frpc:0.69.1
```
