#!/bin/bash
# Install and start the self-hosted Phoenix server (update-phoenix-self-hosted).
# Sourced by deploy/cloudflare/cloudflare.sh and deploy/production/production.sh
# before gunicorn and llm-worker, which require it. Expects APP_NAME, APP_DIR
# and DEPLOY_USER.
#
# Phoenix runs from the app's own virtualenv, so server and client versions
# always match. It listens on 127.0.0.1; people reach the UI only through the
# Access-protected tunnel route (phoenix.dhass.org, operator-managed in
# Cloudflare), whose cloudflared connects locally. Its gRPC receiver binds every
# interface and cannot be turned off without making Phoenix read-only, so the
# unit confines all of its sockets to localhost with IPAddressDeny; UFW's
# inbound DROP is a second layer. The final readiness check is the gate:
# any earlier failure shows up there.

PHOENIX_DATA_DIR="/var/lib/$APP_NAME-phoenix"
PHOENIX_ENV="/etc/$APP_NAME/phoenix.env"
PHOENIX_PORT=6006

echo "Setting up Phoenix..."
sudo install -d -o "$DEPLOY_USER" -g "$DEPLOY_USER" -m 700 "$PHOENIX_DATA_DIR"

# JWT signing secret: root-only, generated once, never in the repo or app env.
# 64 hex characters satisfies Phoenix's length, digit and lowercase rules.
if ! sudo test -f "$PHOENIX_ENV"; then
    sudo install -d -m 755 "/etc/$APP_NAME"
    printf 'PHOENIX_SECRET=%s\n' "$(openssl rand -hex 32)" | sudo tee "$PHOENIX_ENV" > /dev/null
    sudo chmod 600 "$PHOENIX_ENV"
    echo "Created $PHOENIX_ENV"
fi

cat > /tmp/phoenix.service << EOL
[Unit]
Description=Phoenix (self-hosted) for $APP_NAME
After=network.target

[Service]
User=$DEPLOY_USER
Group=$DEPLOY_USER
WorkingDirectory=$PHOENIX_DATA_DIR
Environment="PHOENIX_HOST=127.0.0.1"
Environment="PHOENIX_PORT=$PHOENIX_PORT"
Environment="PHOENIX_WORKING_DIR=$PHOENIX_DATA_DIR"
Environment="PHOENIX_ENABLE_AUTH=true"
EnvironmentFile=$PHOENIX_ENV
ExecStart=$APP_DIR/.venv/bin/phoenix serve
IPAddressAllow=localhost
IPAddressDeny=any
UMask=0077
Restart=on-failure
RestartSec=5

[Install]
WantedBy=multi-user.target
EOL

sudo mv /tmp/phoenix.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable phoenix
sudo systemctl restart phoenix

# Wait for the HTTP endpoint; the app requires it.
for _ in $(seq 1 30); do
    if curl -s -o /dev/null "http://127.0.0.1:$PHOENIX_PORT/"; then
        echo "Phoenix is up on 127.0.0.1:$PHOENIX_PORT (data: $PHOENIX_DATA_DIR)"
        return 0 2>/dev/null || exit 0
    fi
    sleep 1
done
echo "ERROR: Phoenix did not answer on 127.0.0.1:$PHOENIX_PORT within 30s"
sudo journalctl -u phoenix -n 30 --no-pager
return 1 2>/dev/null || exit 1
