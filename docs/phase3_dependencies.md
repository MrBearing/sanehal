# フェーズ3の依存更新と実機試験

2026-12-24 時点の基準は本体の [#63](https://github.com/MrBearing/sanehal/pull/63)
マージ後の `186f0e8`。シミュレーターの
[フェーズ2](https://github.com/MrBearing/sanehal_sim/issues/1) は完了した。
次は [#59](https://github.com/MrBearing/sanehal/issues/59) で、依存更新後の
停止・復帰動作と実機センサーの条件を確定する。

## Jazzyの更新対象

[build_depends.repos](../build_depends.repos) にJazzyブランチのコミットを固定する。

| 依存先 | 変更前 | 今回の候補 | 実機で比較する値 |
|---|---|---|---|
| [DynamixelSDK](https://github.com/ROBOTIS-GIT/DynamixelSDK/blob/516ae8632c593d7c84afd2bdee2a2fac965305cc/ros/dynamixel_sdk/CHANGELOG.rst) | 4.0.5 (`69b30fc`) | 4.1.0 (`516ae86`) | Linuxの受信待ちがpollに変更。通信エラー、CPU使用率、100 Hz制御周期の超過回数と最大遅延 |
| [dynamixel_hardware_interface](https://github.com/ROBOTIS-GIT/dynamixel_hardware_interface/blob/1255c42ab41233d8ce8059ed6a8f4202cd424cc8/CHANGELOG.rst) | 1.5.2 (`3375b3d`) | 1.5.5 (`1255c42`) | Sync WriteとBulk Writeのメモリリーク修正。ros2_control_nodeのRSS推移 |

`dynamixel_interfaces` とPlayStationライブラリはJazzy先端と一致した。
Hesaiは[最新の公開タグ](https://github.com/HesaiTechnology/HesaiLidar_ROS_2.0/releases)
`v2.0.12` を維持する。次回はROSドライバーと内包するSDKの差分を一緒に確認する。

## 既存のワークスペースに反映する場合

1. 実機を停止し、対象の作業ツリーと現在のSHAを記録する。未コミットの変更や
   ローカル独自のコミットがある場合は、その内容と統合方法を先に確認する。
2. `setup.bash` は `--skip-existing` を使う。既存の上記2件はそれぞれの
   `origin` がマニフェストの上流と一致することを確認し、`git fetch origin jazzy` で取得後、
   `git switch --detach <マニフェストの40桁のSHA>` で対象を選ぶ。
   ワークスペース直下で `vcs export --exact src` の結果を記録する。
   HesaiのSDKは `git -C src/HesaiLidar_ROS_2.0 submodule status` で `9d5dc4f` を確認する。
3. [READMEの手順](../README.md#raspberry-piでのビルド) で依存を含めてビルド・テストする。
   `source install/setup.bash` 後に以下を実行し、使用するライブラリの場所と版を確認する。

```bash
ros2 pkg prefix dynamixel_sdk
ros2 pkg xml dynamixel_sdk -t version
ros2 pkg prefix dynamixel_hardware_interface
ros2 pkg xml dynamixel_hardware_interface -t version
```

## Pi 5での確認結果

Ubuntu 24.04 / aarch64 / ROS 2 Jazzyで固定したソースのアーカイブを使い、
本体4パッケージと依存5パッケージをビルドした。ハードウェアプラグインが
今回ビルドしたSDKを参照することを確認し、仮想シリアルポートで空読みと
256種類のバイトの往復を確認した。モーターとJT16は起動していない。

- `vcstool` 0.3.0-1 の `vcs validate` はSHA指定の4件で `UnboundLocalError` が発生した。
  `git ls-remote` で4件のJazzy先端とHesaiのタグを照合した。
- 通常のテストでは、画面接続失敗時の `test_missing_display_stops_launch` が
  2回とも12秒でタイムアウトした。初回にUbuntuのApportが動作していた。
  テストに限って `prlimit --core=1:1 -- colcon test` でコアダンプを制限すると
  全133件中、失敗・エラー0件、cppcheckのスキップ15件。XvfbでのRViz強制終了試験も通過した。
  運用時の設定は変更していない。実機試験前にOperator PCの通常環境で
  [画面接続失敗時の終了動作](phase3_operator.md) を再確認する。
- 追加で `AMENT_CPPCHECK_ALLOW_SLOW_VERSIONS=1` を指定すると、cppcheck 2.13.0 が
  `dynamixel_hardware_interface` の2ファイルで未初期化の疑いを11件報告した。
  旧版1.5.2の同じソースでも11件を再現した。上流での修正状況と
  `id`、`comm_id`、`read_flag`、`data` の使用箇所を追跡する。

## 試験順序

1. [統合試験手順](sanehal2_system_integration.md) の事前確認後、車輪を浮かせて
   R01〜R03、T01〜T04を再試験する。USB抜去からゼロ指令、車輪停止までを別々に測る。
   再接続時にevent番号が同じ場合と変わる場合の両方で、L1を押したまま再始動しないことを確認する。
2. 静止時にJT16の点群を記録する。
   [ROSドライバー](https://github.com/HesaiTechnology/HesaiLidar_ROS_2.0/blob/v2.0.12/src/manager/source_driver_ros2.hpp#L274-L300)
   は `ring` と `timestamp` を出力する。[JT16パーサー](https://github.com/HesaiTechnology/HesaiLidar_SDK_2.0/blob/9d5dc4fc4ade5be5f6a6ca00e71dd4050b054168/libhesai/UdpParser/include/udp1_8_parser.h#L330-L332)
   は同一パケット内の点に共通の時刻を付ける。[現行設定](../sanehal_bringup/config/jt16_serial.yaml)
   はホスト受信時刻でIMU配信は無効。フレーム内の時刻分布、IMU出力可否・単位・同期・取付姿勢を実測して3D SLAMの適用可否を判断する。
3. [#47](https://github.com/MrBearing/sanehal/issues/47) で最低1時間、目標4時間以上の
   試験を行う。上表に加え、RobotとOperatorの負荷、温度、パケット欠落、地図更新を同じ時間軸で記録する。
   監視下での2D SLAM往復試験は [#29の記録](issue29_results_2026-08-24.md)
   にある2.30 mコースの終点誤差 0.374 m・9.3° と比較する。
4. 停止・復帰条件を確定後、[フェーズ4](https://github.com/MrBearing/sanehal/issues/60)
   で地図の保存・再読込、自己位置推定、GazeboでのNav2試験、低速実走の順に進める。
