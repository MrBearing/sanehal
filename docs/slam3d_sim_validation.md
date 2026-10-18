# Gazebo / FAST-LIO導入時の確認記録

日付: 2026-10-18（日本時間）

対象: ROS 2 Jazzy / Gazebo Harmonic、`sanehal_sim`、`sanehal_slam3d`。
実機は使用せず、amd64のJazzyコンテナ内でソフトウェア描画・headless実行した。

## 確認済み

- 車体・仮想センサーのXacro展開とURDFからSDFへの変換。
- Gazebo内の`gz_ros2_control`による2つのコントローラーの有効化。
- 点群変換の4つの単体テスト、既存リポジトリ契約の5つのテスト。
- `colcon test --merge-install --packages-select sanehal_sim`の成功。
- 固定したFAST-LIO、Livox ROS driver、Livox SDK2のビルド。
- `docker/sim/Dockerfile`からのイメージ構築とComposeによる起動。
- 一括起動時に2シミュレーション秒待ってからFAST-LIOを初期化。
- `check_sim.py --drive --require-lio`による直進試験。

直進試験は1秒静止・0.1m/sで3秒直進・1秒停止。
以下は完成したDockerイメージをComposeで一括起動した後の計測結果（周期はシミュレーション時刻基準）。

```json
{
  "rates_hz": {
    "cloud": 9.88,
    "imu": 200.02,
    "truth": 50.0,
    "wheel": 49.99,
    "lio": 10.0
  },
  "displacement_m": 0.29915336459328246,
  "lio_displacement_m": 0.29428872686486546,
  "errors": []
}
```

この比較は初期位置からの平面移動量であり、軌跡全体の精度評価ではない。

Dockerでは固定コミットのソースアーカイブを取得する。ikd-Treeも親リポジトリの
固定gitlinkと同じコミットを明示し、Gitの全履歴取得を避けている。

## 検証中に修正した問題

- 採用FAST-LIOのIMU購読はReliable。ブリッジをSensorData QoSにすると接続せず、
  IMU側は既定のReliable配信とした。点群側はBest Effortで接続できる。
- スポーン直後の落下・接地中にIMU初期化すると推定が発散した。
  シミュレーション時刻で2秒待ってから推定ノードを起動する。
- Velodyne前処理はゼロ時刻を「時刻なし」と解釈して走査時間を推定する。
  瞬間取得の仮想点群には全点`t=0`のOuster互換入力を使用する。

## 続けて確認する項目

- X11 / XWaylandによるGUI表示とRVizの見え方。
- 旋回・周回・傾斜路、長時間の静止ドリフト。
- 正解姿勢とIMU取り付け位置を揃えた軌跡誤差。
- 雑音・点群欠落・5Hz入力、他方式との同条件比較。
- GPU描画環境への対応と実時間性能。
- 実機JT16への切り替え。仮想センサーではシリアル通信・時計・光学原点は検証しない。
