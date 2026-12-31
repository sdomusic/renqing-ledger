# 人情账本（红事 / 白事 / 人情来往）

记随礼、收礼的账本：红事、白事、人情来往三类，支出收入两个方向。
数据存在自己部署的服务器上（SQLite），默认空账本，不带任何数据。

## 功能

- 三类账：**红事**（结婚、生子、乔迁、寿宴…）、**白事**（丧事…）、**人情来往**（节日拜访、探病、红包…）
- 每笔记录：日期、对方、关系、事由、金额、方式（现金/微信/支付宝…）、地点、备注
- 方向分清：我随礼（支出）/ 我收礼（收入）；收礼可标记待回礼 / 已回礼 / 不用回
- 总览：按年看支出、收入、净支出，三类分别统计，每月柱状图，待回礼汇总
- 往来：按人汇总我随了多少、收了多少、净差多少，录入时自动提示对方上次给的数
- 备份：导出 JSON 备份 / CSV 表格，导入 JSON 恢复（导入前自动留快照）
- 首次打开自己设置访问密码，无默认密码；也可用环境变量 `APP_PASSWORD` 指定
- 手机浏览器友好，酒席现场随手记

## 本地部署（推荐：拉 GitHub 构建好的镜像）

```bash
mkdir -p renqing-ledger/data && cd renqing-ledger
cat > docker-compose.yml <<'EOF'
services:
  renqing-ledger:
    image: ghcr.io/sdomusic/renqing-ledger:latest
    container_name: renqing-ledger
    restart: unless-stopped
    ports:
      - "8767:8767"
    environment:
      TZ: "Asia/Shanghai"
    volumes:
      - ./data:/app/data
EOF
docker compose up -d
```

浏览器打开 `http://服务器IP:8767`，首次进入设置密码。

更新到新版本：

```bash
docker compose pull && docker compose up -d
```

数据在 `./data/renqing.db`，更新、重建容器都不丢。备份就是拷走这个文件，
或者在网页「备份」页导出 JSON。

## 自己构建

```bash
docker compose up -d --build
```

## 环境变量

| 变量 | 默认 | 说明 |
|---|---|---|
| `PORT` | `8767` | 监听端口 |
| `DB_PATH` | `/app/data/renqing.db` | 数据库路径 |
| `APP_PASSWORD` | 空 | 填了就用它登录；不填则首次打开网页设置 |
| `TZ` | `Asia/Shanghai` | 时区 |
