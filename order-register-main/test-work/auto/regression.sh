#!/bin/bash
# Regression test script for bug fixes (BUG-001~016)
API=http://127.0.0.1:8081/zwz
REDIS_CLI="C:/Users/Liuqsh21/redis/redis-cli.exe"
MYSQL="/c/Program Files/MySQL/MySQL Server 8.4/bin/mysql -uroot -p123456 --default-character-set=utf8mb4 order -N -e"

login() {
  local user=$1 pass=$2
  local cid=$(curl -s --noproxy '*' "$API/common/captcha/init" | sed -E 's/.*"result":"([^"]+)".*/\1/')
  local code=$("$REDIS_CLI" --raw get "$cid" | tr -d '\r\n')
  curl -s --noproxy '*' -X POST "$API/login" -d "username=$user&password=$pass&captchaId=$cid&code=$code&saveLogin=true" \
    | sed -E 's/.*"result":"([^"]+)".*/\1/'
}

T_ADMIN=$(login admin 123456)
T_USER4=$(login user4 123456)
T_USER2=$(login user2 123456)
echo "ADMIN_TOKEN=${T_ADMIN:0:20}..."
echo "USER4_TOKEN=${T_USER4:0:20}..."
echo "USER2_TOKEN=${T_USER2:0:20}..."

echo "=== R1 BUG-014 dict postLevel ==="
curl -s --noproxy '*' "$API/dictData/getByType/postLevel" -H "accessToken: $T_ADMIN"; echo

echo "=== R2 BUG-015 doctor filter by subjectName=kouqiang ==="
curl -s --noproxy '*' -G "$API/doctor/getByPage" --data-urlencode "subjectName=口腔" -d "pageNumber=1&pageSize=10&sort=id&order=desc" -H "accessToken: $T_ADMIN" \
  | python -c "import sys,json;d=json.load(sys.stdin);rows=d['result']['records'];print('total:',d['result']['total']);print(set(r['subjectName'] for r in rows))"

echo "=== R3 BUG-011 subject empty name ==="
curl -s --noproxy '*' -X POST "$API/hospitalSubject/insertOrUpdate" -d "subName=&subCode=T-EMPTY" -H "accessToken: $T_ADMIN"; echo

echo "=== R4 BUG-012 subject duplicate code ==="
EXIST_CODE=$($MYSQL "SELECT sub_code FROM a_hospital_subject LIMIT 1;" 2>/dev/null | tr -d '\r\n')
echo "existing subCode=$EXIST_CODE"
curl -s --noproxy '*' -X POST "$API/hospitalSubject/insertOrUpdate" -d "subName=T-DUP-TEST&subCode=$EXIST_CODE" -H "accessToken: $T_ADMIN"; echo

echo "=== R5 BUG-013 subject too-long intro ==="
LONG=$(python -c "print('A'*2000)")
curl -s --noproxy '*' -X POST "$API/hospitalSubject/insertOrUpdate" -d "subName=T-LONG&subCode=T-LONG-CODE" --data-urlencode "about=$LONG" -H "accessToken: $T_ADMIN"; echo

echo "=== R6 BUG-008 scheduling past date / bad step ==="
DOC_ID=$($MYSQL "SELECT id FROM a_doctor LIMIT 1;" 2>/dev/null | tr -d '\r\n')
curl -s --noproxy '*' -X POST "$API/doctorScheduling/addNumber" -d "doctorId=$DOC_ID&date=2020-01-01&step=0&number=1" -H "accessToken: $T_ADMIN"; echo
curl -s --noproxy '*' -X POST "$API/doctorScheduling/addNumber" -d "doctorId=$DOC_ID&date=2026-12-01&step=2&number=1" -H "accessToken: $T_ADMIN"; echo

echo "=== R7 BUG-007 scheduling getByPage without step (was NPE) ==="
curl -s --noproxy '*' -G "$API/doctorScheduling/getByPage" -d "doctorId=$DOC_ID&pageNumber=1&pageSize=5&sort=id&order=desc" -H "accessToken: $T_ADMIN" | head -c 200; echo

echo "=== R8 BUG-002 concurrent addOrder (50 threads, 1 slot) ==="
SID=$($MYSQL "SELECT id FROM a_doctor_scheduling WHERE order_flag=0 LIMIT 1;" 2>/dev/null | tr -d '\r\n')
echo "free scheduling id=$SID"
rm -f /tmp/reg_resp_*.txt
for i in $(seq 1 50); do
  (curl -s --noproxy '*' -X POST "$API/hospitalOrder/addOrder" -d "orderId=$SID" -H "accessToken: $T_USER4" > /tmp/reg_resp_$i.txt) &
done
wait
echo "success count: $(cat /tmp/reg_resp_*.txt | grep -c '预约成功')"
echo "fail sample: $(grep -L '预约成功' /tmp/reg_resp_*.txt | head -1 | xargs cat 2>/dev/null | head -c 120)"
ORDERS=$($MYSQL "SELECT COUNT(*) FROM a_hospital_order WHERE order_id='$SID' AND status=0;" 2>/dev/null | tr -d '\r\n')
FLAG=$($MYSQL "SELECT order_flag FROM a_doctor_scheduling WHERE id='$SID';" 2>/dev/null | tr -d '\r\n')
echo "DB orders for slot=$ORDERS (expect 1), order_flag=$FLAG (expect 1)"
NEW_ORDER_ID=$($MYSQL "SELECT id FROM a_hospital_order WHERE order_id='$SID' AND status=0 LIMIT 1;" 2>/dev/null | tr -d '\r\n')

echo "=== R9 BUG-001 cancel restores slot ==="
curl -s --noproxy '*' -X POST "$API/hospitalOrder/noneOrder" -d "orderId=$NEW_ORDER_ID" -H "accessToken: $T_USER4"; echo
FLAG2=$($MYSQL "SELECT order_flag FROM a_doctor_scheduling WHERE id='$SID';" 2>/dev/null | tr -d '\r\n')
echo "order_flag after cancel=$FLAG2 (expect 0)"

echo "=== R10 BUG-004 state checks ==="
curl -s --noproxy '*' -X POST "$API/hospitalOrder/addOrder" -d "orderId=$SID" -H "accessToken: $T_USER4"; echo
OID=$($MYSQL "SELECT id FROM a_hospital_order WHERE order_id='$SID' AND status=0 LIMIT 1;" 2>/dev/null | tr -d '\r\n')
curl -s --noproxy '*' -X POST "$API/hospitalOrder/payMoney" -d "orderId=$OID" -H "accessToken: $T_USER4"; echo
echo "-- pay again:"
curl -s --noproxy '*' -X POST "$API/hospitalOrder/payMoney" -d "orderId=$OID" -H "accessToken: $T_USER4"; echo
echo "-- cancel:"
curl -s --noproxy '*' -X POST "$API/hospitalOrder/noneOrder" -d "orderId=$OID" -H "accessToken: $T_USER4"; echo
echo "-- cancel again:"
curl -s --noproxy '*' -X POST "$API/hospitalOrder/noneOrder" -d "orderId=$OID" -H "accessToken: $T_USER4"; echo
echo "-- pay after cancel:"
curl -s --noproxy '*' -X POST "$API/hospitalOrder/payMoney" -d "orderId=$OID" -H "accessToken: $T_USER4"; echo

echo "=== R11 BUG-003 ownership check ==="
curl -s --noproxy '*' -X POST "$API/hospitalOrder/addOrder" -d "orderId=$SID" -H "accessToken: $T_USER2"; echo
OID2=$($MYSQL "SELECT id FROM a_hospital_order WHERE order_id='$SID' AND status=0 LIMIT 1;" 2>/dev/null | tr -d '\r\n')
echo "-- user2 pays user4's cancelled order id=$OID2:"
curl -s --noproxy '*' -X POST "$API/hospitalOrder/payMoney" -d "orderId=$OID" -H "accessToken: $T_USER2"; echo
echo "-- user2 cancels user4's cancelled order:"
curl -s --noproxy '*' -X POST "$API/hospitalOrder/noneOrder" -d "orderId=$OID" -H "accessToken: $T_USER2"; echo

echo "=== R12 BUG-005 order list isolation ==="
U4ID=$($MYSQL "SELECT id FROM a_user WHERE username='user4';" 2>/dev/null | tr -d '\r\n')
U2ID=$($MYSQL "SELECT id FROM a_user WHERE username='user2';" 2>/dev/null | tr -d '\r\n')
echo "user4 sees user ids: $(curl -s --noproxy '*' -G "$API/hospitalOrder/getByPage" -d "pageNumber=1&pageSize=50" -H "accessToken: $T_USER4" | python -c "import sys,json;d=json.load(sys.stdin);print(set(r['userId'] for r in d['result']['records']))") (expect {$U4ID})"
echo "user2 sees user ids: $(curl -s --noproxy '*' -G "$API/hospitalOrder/getByPage" -d "pageNumber=1&pageSize=50" -H "accessToken: $T_USER2" | python -c "import sys,json;d=json.load(sys.stdin);print(set(r['userId'] for r in d['result']['records']))") (expect {$U2ID})"

echo "=== cleanup test data ==="
$MYSQL "DELETE FROM a_hospital_order WHERE order_id='$SID'; DELETE FROM a_hospital_subject WHERE sub_code LIKE 'T-%' OR sub_name LIKE 'T-%'; UPDATE a_doctor_scheduling SET order_flag=0 WHERE id='$SID';" 2>/dev/null
echo "DONE"
