package cn.zwz.doctor.controller;

import cn.zwz.basics.baseVo.Result;
import cn.zwz.doctor.entity.Doctor;
import cn.zwz.doctor.entity.DoctorScheduling;
import cn.zwz.doctor.service.IDoctorSchedulingService;
import cn.zwz.doctor.service.IDoctorService;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.mockito.ArgumentCaptor;
import org.mockito.InjectMocks;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;

import java.time.LocalDate;

import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.*;

/**
 * 医生放号核心业务单元测试。
 *
 * 说明：Service 层（IDoctorSchedulingServiceImpl）为空实现，业务逻辑集中在
 * Controller，故直接测试 DoctorSchedulingController。
 *
 * @author 测试
 */
@ExtendWith(MockitoExtension.class)
class DoctorSchedulingControllerTest {

    @Mock
    private IDoctorSchedulingService iDoctorSchedulingService;

    @Mock
    private IDoctorService iDoctorService;

    @InjectMocks
    private DoctorSchedulingController controller;

    @Test
    @DisplayName("放号：医生不存在返回错误")
    void addNumber_whenDoctorNotExist() {
        when(iDoctorService.getById("d1")).thenReturn(null);

        Result<Object> r = controller.addNumber("d1", "2026-11-01", 0, 10);

        assertFalse(r.isSuccess());
        assertEquals("医生不存在", r.getMessage());
        verify(iDoctorSchedulingService, never()).saveOrUpdate(any());
    }

    @Test
    @DisplayName("放号：放号数量小于1返回错误")
    void addNumber_whenNumberInvalid() {
        Doctor doctor = mock(Doctor.class);
        when(iDoctorService.getById("d1")).thenReturn(doctor);

        Result<Object> r = controller.addNumber("d1", LocalDate.now().plusDays(7).toString(), 0, 0);

        assertFalse(r.isSuccess());
        assertEquals("放号数必须大于0", r.getMessage());
        verify(iDoctorSchedulingService, never()).saveOrUpdate(any());
    }

    @Test
    @DisplayName("放号：不能为过去的日期放号（BUG-008 回归）")
    void addNumber_whenDateInPast() {
        Doctor doctor = mock(Doctor.class);
        when(iDoctorService.getById("d1")).thenReturn(doctor);

        Result<Object> r = controller.addNumber("d1", LocalDate.now().minusDays(1).toString(), 0, 1);

        assertFalse(r.isSuccess());
        assertEquals("不能为过去的日期放号", r.getMessage());
        verify(iDoctorSchedulingService, never()).saveOrUpdate(any());
    }

    @Test
    @DisplayName("放号：非法时段应被拒绝（BUG-008 回归）")
    void addNumber_whenStepInvalid() {
        Doctor doctor = mock(Doctor.class);
        when(iDoctorService.getById("d1")).thenReturn(doctor);

        Result<Object> r = controller.addNumber("d1", LocalDate.now().plusDays(7).toString(), 5, 1);

        assertFalse(r.isSuccess());
        assertEquals("放号时段不合法，0为上午，1为下午", r.getMessage());
        verify(iDoctorSchedulingService, never()).saveOrUpdate(any());
    }

    @Test
    @DisplayName("放号：日期格式非法应被拒绝（BUG-008 回归）")
    void addNumber_whenDateFormatInvalid() {
        Doctor doctor = mock(Doctor.class);
        when(iDoctorService.getById("d1")).thenReturn(doctor);

        Result<Object> r = controller.addNumber("d1", "2026/13/45", 0, 1);

        assertFalse(r.isSuccess());
        assertEquals("放号日期格式不正确，应为 yyyy-MM-dd", r.getMessage());
        verify(iDoctorSchedulingService, never()).saveOrUpdate(any());
    }

    @Test
    @DisplayName("放号：正常放号插入对应数量的号源记录")
    void addNumber_success() {
        Doctor doctor = mock(Doctor.class);
        when(doctor.getId()).thenReturn("d1");
        when(doctor.getDoctorName()).thenReturn("李医生");
        when(iDoctorService.getById("d1")).thenReturn(doctor);
        // BUG-008 修复后禁止为过去日期放号，测试日期须动态取未来日期，避免随时间失效
        String futureDate = LocalDate.now().plusDays(7).toString();

        Result<Object> r = controller.addNumber("d1", futureDate, 0, 3);

        assertTrue(r.isSuccess());
        assertEquals("放号成功", r.getMessage());

        ArgumentCaptor<DoctorScheduling> captor = ArgumentCaptor.forClass(DoctorScheduling.class);
        verify(iDoctorSchedulingService, times(3)).saveOrUpdate(captor.capture());
        assertEquals(3, captor.getAllValues().size());
        assertEquals("d1", captor.getAllValues().get(0).getDoctorId());
        assertEquals("李医生", captor.getAllValues().get(0).getDoctorName());
        assertEquals(0, captor.getAllValues().get(0).getOrderFlag());
        assertEquals("3", captor.getAllValues().get(2).getNumber());
        assertEquals(futureDate, captor.getAllValues().get(0).getDate());
    }

    /*
     * 备注（对应代码评审表）：getByPage() 在 step 参数为空时，会因
     * scheduling.getStep().equals("0") 抛 NullPointerException。
     * 该缺陷已记录在《代码评审表.md》中，这里不重复调用以免测试本身崩溃。
     */
}
