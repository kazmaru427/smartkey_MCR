# SmartKey 動作試験

このブランチの test/ だけで動く試験版。Discord → Python → TCP 5000 → XIAO ESP32S3 の構成で、Python が接続を開始する。実際のサーボや GPIO は操作しない。ドア入力も模擬値。TCP は試験用の平文・認証なしのため、PC 内か専用の隔離ネットワークだけで使用する。旧版や本番の鍵には接続しない。

## PC だけで検証

Python 3.11 以降と g++ を用意し、test ディレクトリで実行する。Discord のアカウントや Wi-Fi 設定は不要。テストはローカル TCP と、ボードと同じ C++ の制御ロジックを使う。Discord の受信イベントと送信先はモックで代用する。

Linux

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
g++ -std=c++17 -shared -fPIC -o sim.so native.cpp
python -m unittest -v
```

Windows PowerShell（64 bit Python と MinGW-w64）

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
g++ -std=c++17 -shared -static -o sim.dll native.cpp
.\.venv\Scripts\python.exe -m unittest -v
```

8 件すべて OK なら自動試験に合格。タイマー周回、重複要求、駆動中の開放警報、権限、往復通信、オフライン、切断、無応答、応答 ID 不一致を検証する。

## テスト用 Discord と接続する場合

1. 上の環境で python simulator.py を実行する。127.0.0.1 のみで待ち受ける。
2. 別端末で同じ仮想環境を有効化する。専用 Bot の Message Content Intent を有効にし、試験チャンネルの閲覧と送信を許可する。
3. プロセス環境変数 TEST_GUILD、TEST_CHANNEL、TEST_ROLE に各 ID、TEST_TOKEN に専用トークンを設定する。全員ロールは使用不可。トークンをファイルにコミットしない。TEST_HOST は PC 内なら未設定。
4. python server.py を起動し、許可したロールで「あけて」「しめて」「状態」を送る。駆動結果には [TEST] と表示される。権限外や DM は無視する。状態はドアだけを示し、鍵位置は常に未確認。

## XIAO での模擬試験

Arduino ESP32 core 3.3.8 でビルド確認。サーボ配線を外した試験用ボードを使う。firmware/secrets.h がない場合は Wi-Fi 無効。隔離 LAN で試す場合だけ、同ファイルで TEST_SSID と TEST_PASSWORD を文字列マクロとして定義する。

```sh
arduino-cli compile --fqbn esp32:esp32:XIAO_ESP32S3 firmware
```

書き込み後、シリアルモニター（115200 bps）に表示された IP を TEST_HOST に指定。PC の simulator.py は不要。シリアルから 1 を送るとドア開、0 で閉。10 秒連続開放で警報。接続回復時にも継続中の警報は STATUS で取得できる。切断中に閉じた過去の警報は保存しない。

## 通信と本番移行条件

半角数字の要求 ID と OPEN / CLOSE / STATUS を空白で区切り LF で終える。応答は同じ ID と結果、非同期警報は 0 ALARM。要求 ID は接続内で単調増加。同時処理は 1 件で、応答の期限は 3 秒。結果不明時は接続を破棄し、操作は再送しない。4 秒ごとに状態を照会する。

main への反映前に、Linux と実 Discord での試験、相互認証と暗号化、操作の有効期限、再起動・停電・手動解錠の安全確認、実機の配線と駆動範囲の確認、鍵位置の検出方法の決定が必要。現版には実駆動機能を含めない。
