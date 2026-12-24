# Project SANEHAL

[![ci_jazzy](https://github.com/MrBearing/sanehal/actions/workflows/ci_jazzy.yaml/badge.svg)](https://github.com/MrBearing/sanehal/actions/workflows/ci_jazzy.yaml)

## 事前準備

SANEHAL-2の統合試験と通常運用は
[`docs/sanehal2_system_integration.md`](docs/sanehal2_system_integration.md)
に従ってください。Robot側処理はRaspberry Pi 5、RViz・ゲームパッド・試験統括は
Operator PCで実行します。
Issue #29の試験結果は
[`docs/issue29_results_2026-08-24.md`](docs/issue29_results_2026-08-24.md)
に記録します。

### ROS 2 Jazzyのインストール

Ubuntu 24.04へROS 2 Jazzyをインストールし、依存導入前に環境をsourceします。
Operator PCがUbuntu 24.04以外の場合は、後述のOperator containerを使用してください。

```bash
source /opt/ros/jazzy/setup.bash
```

### Raspberry Piでのセットアップ

Raspberry Piでは本体だけをクローンします。Hesaiドライバーの追加依存とセットアップツールを先に導入します。

```bash
sudo apt-get update
sudo apt-get install -y libboost-all-dev libyaml-cpp-dev python3-rosdep python3-vcstool python3-colcon-common-extensions
mkdir -p ~/ws_sanehal/src
cd ~/ws_sanehal/src
git clone --branch jazzy https://github.com/MrBearing/sanehal.git
cd sanehal
source /opt/ros/jazzy/setup.bash
./setup.bash --robot
```

`--robot` は実機の起動に必要なソースを `build_depends.repos` から取得します。
Operator用のPlayStationライブラリは取り込みません。Operatorもネイティブで
ビルドする場合は引数なしの `./setup.bash` を使ってください。
どちらのモードも既存のチェックアウトを更新せず、指定したパッケージの依存関係だけを
`rosdep` に渡します。別リポジトリのシミュレーターは対象外です。
旧版から移行する場合は、[Dynamixel依存の更新とフェーズ3の検証手順](docs/phase3_dependencies.md)
でソースとビルド後のバージョンを確認してください。

### JT16とDynamixelのrulesファイル追加とデバイス再起動

```bash
# src/sanehal下で
sudo usermod -aG dialout "$USER"
sudo cp dev_rules/*.rules /etc/udev/rules.d/
sudo udevadm control --reload-rules
sudo udevadm trigger
ls -l /dev/jt16_rs485 /dev/jt16_rs232 /dev/dxhub
```

JT16の2つのUSB-serial adapterは`dev_rules/99-jt16.rules`に記録された
vendor/product/serial番号で識別されます。別のadapterへ交換した場合は、
`udevadm info --attribute-walk --name=/dev/ttyUSB0`等で実機の属性を確認して
ruleを更新してください。実行ユーザーは`dialout` groupに所属している必要があります。
group追加後はログアウトして再ログインしてください。

[参考](http://linux-tips.org/t/prevent-modem-manager-to-capture-usb-serial-devices/284/2)

## Raspberry Piでのビルド

ワークスペースのルートで実行します。Operatorも含める場合は引数なしでセットアップし、
下記の `--packages-up-to sanehal_bringup` を両方とも `--packages-up-to sanehal` に変更します。

```bash
source /opt/ros/jazzy/setup.bash
cd ~/ws_sanehal
colcon build --symlink-install --packages-up-to sanehal_bringup
source install/setup.bash
colcon test --packages-up-to sanehal_bringup
colcon test-result --verbose
```

## 動作確認
```bash
. install/setup.bash
ros2 launch sanehal_bringup jt16.launch.py       # JT16 driverのみ
ros2 launch sanehal_bringup sanehal.launch.py    # Raspberry Pi上のRobot + JT16 + 2D SLAM
ros2 launch sanehal_operator operator.launch.py  # Operator環境上での表示のみ
```

Robot bringupはRVizを起動しません。Ubuntu 26.04 Operator PCでは、ROS 2
JazzyをUbuntu 24.04 container内で実行します。VS Codeを使わない通常起動は
次の通りです。詳細は `sanehal_operator/README.md` を参照してください。

```bash
cd ~/ws_sanehal/src/sanehal
ROS_DOMAIN_ID=42 scripts/operator/configure.sh  # 配備ごとに値を選ぶ
scripts/operator/up.sh
```

For USB PlayStation gamepad teleoperation, identify its stable
`/dev/input/by-id/*-event-joystick` link and pass it during configuration:

```bash
ROS_DOMAIN_ID=42 \
GAMEPAD_BY_ID=/dev/input/by-id/<controller>-event-joystick \
GAMEPAD_MODEL=DualSense \
scripts/operator/configure.sh
scripts/operator/up.sh
```

See `sanehal_operator/README.md` for the mandatory mapping and raised-wheel
safety tests. Bluetooth is not used; the controller connects to the host with a
USB data cable. After connecting a DualShock 3, press its PS button and verify
live axis/button changes before enabling Robot drive power; receiving only
neutral Joy messages does not prove that the controller is active. After any
USB disconnect/reconnect, rerun `configure.sh` and recreate the Operator
container even if the by-id link resolves to the same event number.

RobotとOperator PCで同じ`ROS_DOMAIN_ID`、`rmw_fastrtps_cpp`、discovery
設定を使用してください。実機なしのgraph/TF確認には次を使用できます。

```bash
ros2 launch sanehal_bringup sanehal.launch.py use_mock_hardware:=true \
  start_lidar:=false start_pointcloud_to_laserscan:=false start_slam:=false
```

## 開発PCでシミュレーションを使う

[シミュレーション用リポジトリ](https://github.com/MrBearing/sanehal_sim)を
本体と同じ `src` の下に並べます。開発PCで両方を新規に取得する場合は
[sim_workspace.repos](https://github.com/MrBearing/sanehal_sim/blob/jazzy/sim_workspace.repos)
も使えます。本体を旧版から更新する場合は、先に本体の
`jazzy` を更新し、同名のシミュレーションパッケージが残っていないことを確認してください。

```bash
cd ~/ws_sanehal/src
# 本体の sanehal/ がある状態で、初回だけ実行
git clone --branch jazzy https://github.com/MrBearing/sanehal_sim.git
cd sanehal_sim
scripts/sim/run.sh --headless
```

Dockerでの走行試験、GUI、ネイティブビルドの手順は
[シミュレーターのREADME](https://github.com/MrBearing/sanehal_sim#readme)を参照してください。
実機とシミュレーションは同名の速度指令トピックを使います。実機用のRobot・Operatorは
同一ドメイン、シミュレーションは別ドメイン（既定101）で運用してください。
