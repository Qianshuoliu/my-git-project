package cn.zwz.doctor.controller;

import cn.zwz.basics.baseVo.Result;
import cn.zwz.basics.utils.SecurityUtil;
import cn.zwz.data.entity.User;
import cn.zwz.doctor.entity.Doctor;
import cn.zwz.doctor.entity.DoctorScheduling;
import cn.zwz.doctor.entity.HospitalOrder;
import cn.zwz.doctor.service.IDoctorSchedulingService;
import cn.zwz.doctor.service.IDoctorService;
import cn.zwz.doctor.service.IHospitalOrderService;
import com.baomidou.mybatisplus.core.conditions.update.UpdateWrapper;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Disabled;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.mockito.ArgumentCaptor;
import org.mockito.InjectMocks;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;

import java.math.BigDecimal;

import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.*;

/**
 * 挂号订单核心业务单元测试（预约 / 付款 / 取消）。
 *
 * 说明：本项目的 Service 层（IHospitalOrderServiceImpl）为空实现，业务逻辑全部
 * 集中在 Controller 中，因此这里的测试直接针对 HospitalOrderController。
 *
 * @author 测试
 */
@ExtendWith(MockitoExtension.class)
class HospitalOrderControllerTest {

    @Mock
    private IHospitalOrderService iHospitalOrderService;

    @Mock
    private SecurityUtil securityUtil;

    @Mock
    private IDoctorService iDoctorService;

    @Mock
    private IDoctorSchedulingService iDoctorSchedulingService;

    @InjectMocks
    private HospitalOrderController controller;

    private User currUser;
    private DoctorScheduling scheduling;
    private Doctor doctor;

    @BeforeEach
    void setUp() {
        currUser = mock(User.class);
        lenient().when(currUser.getId()).thenReturn("u1");
        lenient().when(currUser.getNickname()).thenReturn("张三");
        lenient().when(securityUtil.getCurrUser()).thenReturn(currUser);

        doctor = mock(Doctor.class);
        lenient().when(doctor.getId()).thenReturn("d1");
        lenient().when(doctor.getDoctorName()).thenReturn("李医生");
        lenient().when(doctor.getOrderMoney()).thenReturn(new BigDecimal("10.00"));

        scheduling = new DoctorScheduling();
        scheduling.setId("ds1");
        scheduling.setDoctorId("d1");
        scheduling.setDoctorName("李医生");
        scheduling.setNumber("1");
        scheduling.setStep("0");
        scheduling.setDate("2026-11-01");
        scheduling.setOrderFlag(0);
    }

    // ---------- 预约 addOrder ----------

    @Test
    @DisplayName("预约：号源不存在返回错误")
    void addOrder_whenSchedulingNotExist() {
        when(iDoctorSchedulingService.getById("nope")).thenReturn(null);

        Result<Object> r = controller.addOrder("nope");

        assertFalse(r.isSuccess());
        assertEquals("号源不存在", r.getMessage());
        verify(iHospitalOrderService, never()).saveOrUpdate(any());
    }

    @Test
    @DisplayName("预约：号源已被别人预约返回错误")
    void addOrder_whenOrderFlagAlreadyTaken() {
        scheduling.setOrderFlag(1);
        when(iDoctorSchedulingService.getById("ds1")).thenReturn(scheduling);
        // BUG-002 修复后：先校验医生，再用原子 UPDATE 抢占号源
        when(iDoctorService.getById("d1")).thenReturn(doctor);
        // 原子抢占失败（WHERE order_flag=0 影响行数为 0），模拟并发被他人抢走
        when(iDoctorSchedulingService.update(any(UpdateWrapper.class))).thenReturn(false);

        Result<Object> r = controller.addOrder("ds1");

        assertFalse(r.isSuccess());
        assertEquals("您手慢拉,该号已被别人预约!", r.getMessage());
        verify(iHospitalOrderService, never()).saveOrUpdate(any());
    }

    @Test
    @DisplayName("预约：医生不存在返回错误")
    void addOrder_whenDoctorNotExist() {
        when(iDoctorSchedulingService.getById("ds1")).thenReturn(scheduling);
        when(iDoctorService.getById("d1")).thenReturn(null);

        Result<Object> r = controller.addOrder("ds1");

        assertFalse(r.isSuccess());
        assertEquals("医生不存在", r.getMessage());
    }

    @Test
    @DisplayName("预约：正常预约成功，号源被原子抢占并生成订单")
    void addOrder_success() {
        when(iDoctorSchedulingService.getById("ds1")).thenReturn(scheduling);
        when(iDoctorService.getById("d1")).thenReturn(doctor);
        // BUG-002 修复后：号源通过原子 UPDATE 抢占，打桩为抢占成功
        when(iDoctorSchedulingService.update(any(UpdateWrapper.class))).thenReturn(true);

        Result<Object> r = controller.addOrder("ds1");

        assertTrue(r.isSuccess());
        assertEquals("预约成功!", r.getMessage());
        // 号源抢占必须是原子 UPDATE（WHERE order_flag=0），而非内存对象先查后改
        ArgumentCaptor<UpdateWrapper> grabCaptor = ArgumentCaptor.forClass(UpdateWrapper.class);
        verify(iDoctorSchedulingService).update(grabCaptor.capture());
        String setSql = grabCaptor.getValue().getSqlSet();
        assertNotNull(setSql, "原子抢占需设置 order_flag");
        assertTrue(setSql.contains("order_flag"), "原子抢占需更新 order_flag，实际：" + setSql);
        // 生成订单并保存
        ArgumentCaptor<HospitalOrder> captor = ArgumentCaptor.forClass(HospitalOrder.class);
        verify(iHospitalOrderService).saveOrUpdate(captor.capture());
        HospitalOrder order = captor.getValue();
        assertEquals("u1", order.getUserId());
        assertEquals("张三", order.getUserName());
        assertEquals("ds1", order.getOrderId());
        assertEquals("李医生", order.getDoctorName());
        assertEquals(new BigDecimal("10.00"), order.getMoneyData());
    }

    // ---------- 取消 noneOrder ----------

    @Test
    @DisplayName("取消：挂号单不存在返回错误")
    void noneOrder_whenOrderNotExist() {
        when(iHospitalOrderService.getById("o1")).thenReturn(null);

        Result<Object> r = controller.noneOrder("o1");

        assertFalse(r.isSuccess());
        assertEquals("挂号单不存在", r.getMessage());
    }

    @Test
    @DisplayName("取消：正常取消后订单状态置为已取消")
    void noneOrder_success() {
        HospitalOrder order = new HospitalOrder();
        order.setId("o1");
        order.setStatus(0);
        // BUG-003 修复后需校验订单归属，故须设置本人 userId
        order.setUserId("u1");
        order.setOrderId("ds1");
        when(iHospitalOrderService.getById("o1")).thenReturn(order);

        Result<Object> r = controller.noneOrder("o1");

        assertTrue(r.isSuccess());
        assertEquals(1, order.getStatus());
    }

    @Test
    @DisplayName("取消：号源应被释放（BUG-001 回归）")
    void noneOrder_shouldReleaseScheduling() {
        HospitalOrder order = new HospitalOrder();
        order.setId("o1");
        order.setStatus(0);
        order.setUserId("u1");
        order.setOrderId("ds1");
        when(iHospitalOrderService.getById("o1")).thenReturn(order);

        Result<Object> r = controller.noneOrder("o1");

        assertTrue(r.isSuccess());
        assertEquals(1, order.getStatus());
        // BUG-001 回归：取消后必须对号源执行 order_flag=0 的回写
        ArgumentCaptor<UpdateWrapper> cap = ArgumentCaptor.forClass(UpdateWrapper.class);
        verify(iDoctorSchedulingService).update(cap.capture());
        String setSql = cap.getValue().getSqlSet();
        assertNotNull(setSql, "取消后应回写号源");
        assertTrue(setSql.contains("order_flag"), "取消后应更新号源 order_flag，实际：" + setSql);
        assertTrue(cap.getValue().getParamNameValuePairs().containsValue(0),
                "号源 order_flag 应被置回 0（可再次预约），实际参数：" + cap.getValue().getParamNameValuePairs());
    }

    // ---------- 付款 payMoney ----------

    @Test
    @DisplayName("付款：挂号单不存在返回错误")
    void payMoney_whenOrderNotExist() {
        when(iHospitalOrderService.getById("o1")).thenReturn(null);

        Result<Object> r = controller.payMoney("o1");

        assertFalse(r.isSuccess());
        assertEquals("挂号单不存在", r.getMessage());
    }

    @Test
    @DisplayName("付款：正常付款后支付标志置为已支付")
    void payMoney_success() {
        HospitalOrder order = new HospitalOrder();
        order.setId("o1");
        order.setMoneyFlag(0);
        // BUG-003 修复后需校验订单归属，故须设置本人 userId
        order.setUserId("u1");
        when(iHospitalOrderService.getById("o1")).thenReturn(order);

        Result<Object> r = controller.payMoney("o1");

        assertTrue(r.isSuccess());
        assertEquals("付款成功", r.getMessage());
        assertEquals(1, order.getMoneyFlag());
    }
}
