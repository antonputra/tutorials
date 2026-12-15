#!/bin/bash
# Step 9. It breaks: every machine on the way can read the password. The fix: TLS.
#   ca      a certificate authority for the lab, and a certificate for tickets.example.com
#   https   the server speaks TLS 1.3 on port 443, and nothing listens on port 80 any more
#   trust   this machine's list of trusted authorities gets the lab's authority
. "$(dirname "$0")/../lib.sh"
ALL="ca https trust"
TLS=$OUT/tls

phase_ca() {
  mkdir -p "$TLS"
  # the authority: a key, and a certificate it signs itself
  openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 -nodes -days 30 \
    -subj "/O=Small Internet Lab/CN=Small Internet Lab Authority" \
    -keyout "$TLS/ca.key" -out "$TLS/ca.crt" 2> /dev/null
  # the site: a key, a request, and the certificate the authority signs for it
  openssl req -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 -nodes \
    -subj "/CN=tickets.example.com" \
    -keyout "$TLS/tickets.example.com.key" -out "$TLS/tickets.example.com.csr" 2> /dev/null
  openssl x509 -req -in "$TLS/tickets.example.com.csr" -days 30 \
    -CA "$TLS/ca.crt" -CAkey "$TLS/ca.key" -CAcreateserial \
    -extfile <(echo "subjectAltName=DNS:tickets.example.com") \
    -out "$TLS/tickets.example.com.crt" 2> /dev/null
  # the load balancer of step 11 wants the certificate and its key in one file
  cat "$TLS/tickets.example.com.crt" "$TLS/tickets.example.com.key" > "$TLS/tickets.example.com.pem"
}

phase_https() {
  start server-site server python3 -u /lab/src/site.py --name server --port 443 \
    --tls "$TLS/tickets.example.com.crt" "$TLS/tickets.example.com.key"
  wait_listen server t 443
}

phase_trust() {
  cp "$TLS/ca.crt" /usr/local/share/ca-certificates/small-internet-lab.crt
  update-ca-certificates > /dev/null 2>&1
}

run_phases "$@"
