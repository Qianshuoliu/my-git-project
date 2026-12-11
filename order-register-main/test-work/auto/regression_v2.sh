#!/bin/bash
# Regression v2: remaining tests with ROLE_USER patient accounts
API=http://127.0.0.1:8081/zwz
mq() { "/c/Program Files/MySQL/MySQL Server 8.4/bin/mysql" -uroot -p123456 order -N -e "$1" 2>/dev/null; }

login() {
  local cid=$(curl -s --noproxy '*' "$API/common/captcha/init" | sed -E 's/.*"result":"([^"]+)".*/\1/')
  local code=$("C:/Users/Liuqsh21/redis/redis-cli.exe" --raw get "$cid" | tr -d '\r\n')
  curl -s --noproxy '*' -X POST "$API/login" -d "username=$1&password=$2&captchaId=$cid&code=$code&saveLogin=true" \
    | sed -E 's/.*"result":"([^"]+)".*/\1/'
}

T_ADMIN=$(login admin 123456)
T_P1=$(login 17800000001 123456)
T_P2=$(login 17800000002 123456)
echo "tokens: admin=${T_ADMIN:0:8} p1=${T_P1:0:8} p2=${T_P2:0:8}"

echo "=== R4 BUG-012 subject duplicate code (A01) ==="
curl -s --noproxy '*' -X POST "$API/hospitalSubject/insertOrUpdate" -d "subName=T-DUP-NAME&subCode=A01" -H "accessToken: $T_ADMIN"; echo

echo "=== R6 BUG-008 scheduling past date / bad step ==="
DOC_ID=$(mq "SELECT id FROM a_doctor LIMIT 1;")
echo "doctor=$DOC_ID"
curl -s --noproxy '*' -X POST "$API/doctorScheduling/addNumber" -d "doctorId=$DOC_ID&date=2020-01-01&step=0&number=1" -H "accessToken: $T_ADMIN"; echo
curl -s --noproxy '*' -X POST "$API/doctorScheduling/addNumber" -d "doctorId=$DOC_ID&date=2026-12-01&step=2&number=1" -H "accessToken: $T_ADMIN"; echo

echo "=== R8 BUG-002 concurrent addOrder: 50 threads on 1 slot ==="
SID=$(mq "SELECT id FROM a_doctor_scheduling WHERE order_flag=0 LIMIT 1;")
echo "free slot=$SID"
rm -f /tmp/reg2_resp_*.txt
for i in $(seq 1 50); do
  (curl -s --noproxy '*' -X POST "$API/hospitalOrder/addOrder" -d "orderId=$SID" -H "accessToken: $T_P1" > /tmp/reg2_resp_$i.txt) &
done
wait
echo "success count: $(cat /tmp/reg2_resp_*.txt | grep -c '预约成功')  (expect 1)"
echo "fail sample: $(grep -L '预约成功' /tmp/reg2_resp_*.txt | head -1 | xargs cat 2>/dev/null | head -c 100)"
echo "DB orders on slot: $(mq "SELECT COUNT(*) FROM a_hospital_order WHERE order_id='$SID' AND status=0;")  (expect 1)"
echo "order_flag: $(mq "SELECT order_flag FROM a_doctor_scheduling WHERE id='$SID';")  (expect 1)"

echo "=== R9 BUG-001 cancel restores slot ==="
OID=$(mq "SELECT id FROM a_hospital_order WHERE order_id='$SID' AND status=0 LIMIT 1;")
curl -s --noproxy '*' -X POST "$API/hospitalOrder/noneOrder" -d "orderId=$OID" -H "accessToken: $T_P1"; echo
echo "order_flag after cancel: $(mq "SELECT order_flag FROM a_doctor_scheduling WHERE id='$SID';")  (expect 0)"

echo "=== R10 BUG-004 state checks (P1 re-books, pays, cancels) ==="
curl -s --noproxy '*' -X POST "$API/hospitalOrder/addOrder" -d "orderId=$SID" -H "accessToken: $T_P1"; echo
OID=$(mq "SELECT id FROM a_hospital_order WHERE order_id='$SID' AND status=0 LIMIT 1;")
echo "-- pay:"; curl -s --noproxy '*' -X POST "$API/hospitalOrder/payMoney" -d "orderId=$OID" -H "accessToken: $T_P1"; echo
echo "-- pay again:"; curl -s --noproxy '*' -X POST "$API/hospitalOrder/payMoney" -d "orderId=$OID" -H "accessToken: $T_P1"; echo
echo "-- cancel:"; curl -s --noproxy '*' -X POST "$API/hospitalOrder/noneOrder" -d "orderId=$OID" -H "accessToken: $T_P1"; echo
echo "-- cancel again:"; curl -s --noproxy '*' -X POST "$API/hospitalOrder/noneOrder" -d "orderId=$OID" -H "accessToken: $T_P1"; echo
echo "-- pay after cancel:"; curl -s --noproxy '*' -X POST "$API/hospitalOrder/payMoney" -d "orderId=$OID" -H "accessToken: $T_P1"; echo

echo "=== R11 BUG-003 ownership check (P2 operates P1's order) ==="
curl -s --noproxy '*' -X POST "$API/hospitalOrder/addOrder" -d "orderId=$SID" -H "accessToken: $T_P2" ; echo
OID2=$(mq "SELECT id FROM a_hospital_order WHERE order_id='$SID' AND status=0 AND user_id=(SELECT id FROM a_user WHERE username='17800000001') LIMIT 1;")
echo "P1's new order=$OID2"
echo "-- P2 pays P1's order:"; curl -s --noproxy '*' -X POST "$API/hospitalOrder/payMoney" -d "orderId=$OID2" -H "accessToken: $T_P2"; echo
echo "-- P2 cancels P1's order:"; curl -s --noproxy '*' -X POST "$API/hospitalOrder/noneOrder" -d "orderId=$OID2" -H "accessToken: $T_P2"; echo
echo "-- P1 cancels own order (admin-free slot):"; curl -s --noproxy '*' -X POST "$API/hospitalOrder/noneOrder" -d "orderId=$OID2" -H "accessToken: $T_P1"; echo

echo "=== R12 BUG-005 order list isolation (P1 vs P2) ==="
P1ID=$(mq "SELECT id FROM a_user WHERE username='17800000001';")
P2ID=$(mq "SELECT id FROM a_user WHERE username='17800000002';")
echo "P1 sees: $(curl -s --noproxy '*' -G "$API/hospitalOrder/getByPage" -d "pageNumber=1&pageSize=50&sort=id&order=desc" -H "accessToken: $T_P1" | python -c "import sys,json;d=json.load(sys.stdin);print(set(r['userId'] for r in d['result']['records']))")  (expect {$P1ID})"
echo "P2 sees: $(curl -s --noproxy '*' -G "$API/hospitalOrder/getByPage" -d "pageNumber=1&pageSize=50&sort=id&order=desc" -H "accessToken: $T_P2" | python -c "import sys,json;d=json.load(sys.stdin);print(set(r['userId'] for r in d['result']['records']))")  (expect {$P2ID})"

echo "=== cleanup ==="
mq "DELETE FROM a_hospital_order WHERE order_id='$SID'; UPDATE a_doctor_scheduling SET order_flag=0 WHERE id='$SID'; DELETE FROM a_hospital_subject WHERE sub_name='T-DUP-NAME';"
echo "DONE"
