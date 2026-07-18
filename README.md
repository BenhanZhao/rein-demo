# REIN 下穿隧道内涝封控决策助手 Demo

本目录是从REIN独立 Demo。前端保留 Vue、Element Plus 和 ECharts 技术路线；后端改为单一 FastAPI 服务，统一负责 ESP32 数据接入、SQL 持久化、规则状态机、车辆检测和 Agent 辅助研判。

## 当前闭环

1. ESP32-S3 每 500 ms 上传单个水位传感器的水位和通信状态。
2. 后端保存原始数据并计算上涨速度、到达封闭线时间和数据质量。
3. YOLO + ByteTrack 统计隧道 ROI 内的剩余车辆。
4. 规则引擎输出正常、核查、疏散、建议封闭、已封闭和解封核查状态。
5. 值班页面展示证据并记录确认、否决、封闭和解封动作。
6. Agent 只解释结构化结果，不直接控制道闸。

## 首次运行

在 PowerShell 中进入本目录：

```powershell
.\setup.ps1
.\start.ps1
```

浏览器打开 `http://localhost:8000`。前端已内置演示控制台，ESP32 和 YOLO 尚未接入时也可以模拟水位与车辆数量。

## ESP32 接入

修改 `firmware/rein_node/rein_node.ino` 中的 Wi-Fi、电脑局域网 IP、标定高度和引脚。Arduino IDE 需要安装：

- ArduinoJson
- Adafruit VL53L1X
- ESP32Servo

设备上传接口：

```text
POST /api/v1/telemetry/water
X-Device-Key: rein-demo-device-key
```

电脑和 ESP32 必须处于同一局域网。ESP32 访问地址必须使用电脑局域网 IP，不能写 `localhost`。

## 视频检测

1. 固定摄像头位置、光线和隧道 ROI。
2. 采集模型隧道中的小车图片，训练单类别 `toy_car` 权重。
3. 将权重放到 `weights/toy_car.pt`。
4. 在 `backend/.env` 中设置 `VIDEO_ENABLED=true` 和正确的 `CAMERA_SOURCE`。

USB 摄像头通常使用 `CAMERA_SOURCE=0`；RTSP 或 MJPEG 摄像头填写完整 URL。`TUNNEL_ROI` 使用 0 到 1 的归一化坐标。

## Agent

不配置密钥时，系统使用本地规则生成确定性研判，保证离线 Demo 可用。启用在线 Agent 时，只修改 `backend/.env`：

```text
AGENT_API_KEY=your-new-key
AGENT_BASE_URL=https://api.deepseek.com/v1
AGENT_MODEL=deepseek-chat
```

不要把密钥提交到 Git，也不要复用旧项目中已经暴露的密钥。

当前接口鉴权配置面向局域网 Demo。进入真实部署前，还需要更换 `DEVICE_API_KEY`，并为值班员操作与 Agent 接口增加登录鉴权、HTTPS 和权限审计。

## 数据库

默认使用 `backend/data/rein.db`，属于标准 SQL 数据库。切换 MySQL 时先创建数据库，然后修改：

```text
DATABASE_URL=mysql+pymysql://user:password@127.0.0.1:3306/rein_demo?charset=utf8mb4
```

应用启动时会自动创建表。核心表包括 `sensor_readings`、`vehicle_snapshots`、`rule_configs`、`decision_events`、`operator_actions`、`device_commands` 和 `agent_assessments`。

## 演示顺序

1. 水位低、三辆车：正常通行。
2. 提高水位或快速连续上调：进入限行核查。
3. 水位接近封闭线且仍有车辆：要求先疏散，禁止落闸。
4. 将车辆数降为零：进入建议封闭，可确认落闸。
5. 水位降到解封线以下：进入解封核查，可确认开放。

所有阈值均为沙盘参数，不代表真实工程标准。
