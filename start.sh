#!/bin/bash
# ── AI Model Comparison 起動スクリプト ──────────────────────────────────────

PORT=3000
PYTHON=/usr/bin/python3
DIR="$(cd "$(dirname "$0")" && pwd)"

echo ""
echo "  ╔══════════════════════════════════════╗"
echo "  ║   AI Model Comparison   起動中…     ║"
echo "  ╚══════════════════════════════════════╝"
echo ""

# Python の存在確認
if [ ! -f "$PYTHON" ]; then
  echo "  ✗ Python3 が見つかりません: $PYTHON"
  echo "    https://python.org からインストールしてください"
  exit 1
fi

# サーバーファイルの確認
if [ ! -f "$DIR/server.py" ]; then
  echo "  ✗ server.py が見つかりません: $DIR/server.py"
  exit 1
fi

# すでにポートが使用中か確認
PORT_IN_USE=false
if lsof -Pi :$PORT -sTCP:LISTEN -t >/dev/null 2>&1; then
  PORT_IN_USE=true
fi

if $PORT_IN_USE; then
  echo "  ✓ サーバーはすでに起動済みです (port $PORT)"
else
  echo "  → サーバーを起動します (port $PORT)..."
  cd "$DIR"
  PORT=$PORT "$PYTHON" server.py > /tmp/aicomp_server.log 2>&1 &
  SERVER_PID=$!
  echo "  ✓ PID: $SERVER_PID"

  # 起動確認（最大10秒待機）
  READY=false
  for i in $(seq 1 10); do
    sleep 1
    if lsof -Pi :$PORT -sTCP:LISTEN -t >/dev/null 2>&1; then
      READY=true
      break
    fi
    echo "  ... 起動待ち ($i/10)"
  done

  if ! $READY; then
    echo ""
    echo "  ✗ サーバーの起動に失敗しました。ログを確認してください:"
    echo "    cat /tmp/aicomp_server.log"
    cat /tmp/aicomp_server.log
    exit 1
  fi
fi

echo ""
echo "  ✓ サーバー起動完了"
echo "  → ブラウザで開きます: http://localhost:$PORT"
echo ""

# ブラウザを開く
open "http://localhost:$PORT"

echo "  ※ このウィンドウを閉じるとサーバーが停止します (Ctrl+C で終了)"
echo ""

# フォアグラウンドで待機（Ctrl+C で終了）
wait $SERVER_PID 2>/dev/null
