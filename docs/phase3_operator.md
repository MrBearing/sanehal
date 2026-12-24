# フェーズ3　Operator机上試験

2026-12-24、[本体 #59](https://github.com/MrBearing/sanehal/issues/59)。
Ubuntu 26.04.1ホスト、Ubuntu 24.04のOperatorイメージ、ROS 2 Jazzy。
Dockerのネットワークを無効にし、実機、USB入力デバイス、Robot側ノードを接続せずに測定した。

## 操作系の停止と復帰

変更前（8426d11）では存在しないX11画面を指定したときと、起動後にRVizを
SIGKILLで終了させたときの双方でJoyと速度指令ノードが生き残った。
模擬JoyでL1と前進を保持すると、RViz終了後の1秒間にも試験用トピックに
0.05 m/sの指令が続いた。

| 条件 | 変更後の観測 |
|---|---|
| X11接続失敗 | 非ゼロ指令なし。Joy、速度指令ノード、launchが終了 |
| 前進中にRVizを強制終了 | 約12 msでゼロ指令を受信。Joyと速度指令ノードも終了 |
| Joy送信を停止 | 約264 msでゼロ指令を受信 |
| 起動時またはタイムアウト後にL1を押したまま前進 | 動作せず。L1を離して左スティックを中央に戻し、再度押すと復帰 |
| 軸が欠落したJoy | ゼロを送信し、再度中立操作を要求 |
| by-idリンクを同じデバイスに再接続 | 操作用の起動に限りComposeが毎回 `--force-recreate` を指定 |
| リンク消失、別デバイスへ変更 | Compose実行前に起動を拒否 |

時間はローカル受信側の単調時計で測った各1回の参考値。車輪停止までの時間や上限は未測定。
Joy試験は実際のRViz、joy_node、gamepad_teleop_nodeと専用トピックを使う。
USBの起動確認は一時リンクと模擬Composeを使う。実デバイスの抜き差しは未確認。
Jazzy環境でXvfbをインストールし、依存解決後にワークスペースで以下を実行する。

```bash
colcon build --packages-up-to sanehal_operator
source install/setup.bash
colcon test --packages-select sanehal_operator --return-code-on-test-failure
colcon test-result --verbose
```

通常の終了時にはROSコンテキストの停止前にゼロを送信する。プロセス強制終了や通信断では
ゼロが届く保証はない。Robot側の0.5秒の指令タイムアウト設定は維持する。
RVizノードの存在確認では画面のフリーズや地図更新の停止を検出できない。
監視が失われたらL1を離し、車体停止を確認する。操作系を自動再起動しない。
USB再接続後は以前のOperatorを停止し、同じby-id指定で `configure.sh` と `up.sh` を
再実行する。[実機の確認手順](sanehal2_system_integration.md#teleoperation-safety-sequence)に従う。

## OccupancyGridの描画

[本体 #53](https://github.com/MrBearing/sanehal/issues/53) と同じ71×85セル、0.05 m/セルの
模擬地図をReliable、Transient Localで配信。RViz 14.1.22、rviz_ogre_vendor 14.1.22、
Mesa 25.2.8。X11接続失敗はRViz起動時に発生する。今回のシェーダーエラーは
OpenGL初期化に成功し、地図サイズのログが出た後に発生した。
[上流の報告 ros2/rviz#463](https://github.com/ros2/rviz/issues/463)にも同じエラーがある。

| 描画 | 元のイメージ | 修正後 |
|---|---|---|
| Intel Graphics LNL、OpenGL 4.6 | 異なる型のsamplerが同じユニットを参照 | 地図受信、リンクエラーなし |
| llvmpipe、OpenGL 4.5、Xvfb | 同じエラー | 地図受信、リンクエラーなし、画面確認済み |

Operatorイメージの既知のシェーダーに限り、パレット用samplerのユニットをリンク時点で
1に割り当てる。GL_ARB_shading_language_420packに依存する。元ファイルのハッシュが
変わった場合は書き換えず、ビルドログに再試験を促す。ホストのROSには適用しない。

![仮想画面で確認した未知・空き・占有の3領域](images/operator_map_sw.png)

表示用のテストパターンだけを配信したため、他のセンサーやTFの警告は残る。
以下はリポジトリのルートからX11またはXWaylandで再現する例。
比較用にはビルド時に `--build-arg RVIZ_PALETTE_FIX=0` を追加する。

```bash
docker build -t sanehal-operator:bench -f docker/operator/Dockerfile .
(
  set -eo pipefail
  auth=$(mktemp)
  trap 'rm -f "$auth"' EXIT
  xauth nlist "$DISPLAY" | sed 's/^..../ffff/' | xauth -f "$auth" nmerge -
  render=(-e LIBGL_ALWAYS_SOFTWARE=1)
  # GPU試験では直前の行を次の行に置き換える
  # render=(--device /dev/dri --group-add "$(getent group video | cut -d: -f3)" --group-add "$(getent group render | cut -d: -f3)")
  docker run --rm --init --network none --cap-drop ALL "${render[@]}" \
    -e DISPLAY -e XAUTHORITY=/run/xauth -e QT_QPA_PLATFORM=xcb \
    -v "$auth:/run/xauth:ro" -v /tmp/.X11-unix:/tmp/.X11-unix:ro \
    -v "$PWD/scripts/operator/check_map.py:/check_map.py:ro" \
    sanehal-operator:bench python3 /check_map.py
)
```

他のGPU、Ubuntu 24.04ホスト、実機SLAMの地図は未確認。
次に実機のUSB再接続、JT16の形式と同期、[長時間試験 #47](https://github.com/MrBearing/sanehal/issues/47)
でのRobotとOperatorの時系列、実際の車輪停止時間を記録する。
