package cn.zwz.doctor.controller;

import cn.zwz.basics.baseVo.PageVo;
import cn.zwz.basics.baseVo.Result;
import cn.zwz.basics.utils.PageUtil;
import cn.zwz.basics.utils.ResultUtil;
import cn.zwz.basics.utils.SecurityUtil;
import cn.zwz.data.entity.User;
import cn.zwz.data.utils.ZwzNullUtils;
import cn.zwz.data.vo.RoleDTO;
import cn.zwz.doctor.entity.Doctor;
import cn.zwz.doctor.entity.DoctorScheduling;
import cn.zwz.doctor.entity.HospitalOrder;
import cn.zwz.doctor.service.IDoctorSchedulingService;
import cn.zwz.doctor.service.IDoctorService;
import cn.zwz.doctor.service.IHospitalOrderService;
import com.baomidou.mybatisplus.core.conditions.query.QueryWrapper;
import com.baomidou.mybatisplus.core.conditions.update.UpdateWrapper;
import com.baomidou.mybatisplus.core.metadata.IPage;
import io.swagger.annotations.Api;
import io.swagger.annotations.ApiOperation;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.web.bind.annotation.*;
import org.springframework.transaction.annotation.Transactional;

import java.util.List;
import java.util.Objects;

/**
 * @author 郑为中
 */
@RestController
@Api(tags = "挂号管理接口")
@RequestMapping("/zwz/hospitalOrder")
@Transactional
public class HospitalOrderController {

    private static final String ROLE_ADMIN = "ROLE_ADMIN";

    @Autowired
    private IHospitalOrderService iHospitalOrderService;

    @Autowired
    private SecurityUtil securityUtil;

    @Autowired
    private IDoctorService iDoctorService;

    @Autowired
    private IDoctorSchedulingService iDoctorSchedulingService;

    /**
     * 判断当前用户是否为超级管理员
     */
    private boolean isAdmin(User user) {
        if(user == null || user.getRoles() == null) {
            return false;
        }
        for(RoleDTO role : user.getRoles()) {
            if(Objects.equals(ROLE_ADMIN, role.getName())) {
                return true;
            }
        }
        return false;
    }

    @RequestMapping(value = "/getMyOrderList", method = RequestMethod.POST)
    @ApiOperation(value = "查询我的挂号")
    public Result<IPage<HospitalOrder>> getMyOrderList(@ModelAttribute HospitalOrder order,@ModelAttribute PageVo page){
        User currUser = securityUtil.getCurrUser();
        QueryWrapper<HospitalOrder> qw = new QueryWrapper<>();
        qw.eq("user_id",currUser.getId());
        qw.orderByDesc("create_time");
        if(!ZwzNullUtils.isNull(order.getDateTime())) {
            qw.eq("date_time",order.getDateTime());
        }
        if(!ZwzNullUtils.isNull(order.getDoctorName())) {
            qw.like("doctor_name",order.getDoctorName());
        }
        return new ResultUtil<IPage<HospitalOrder>>().setData(iHospitalOrderService.page(PageUtil.initMpPage(page),qw));
    }

    @RequestMapping(value = "/payMoney", method = RequestMethod.POST)
    @ApiOperation(value = "挂号付款")
    public Result<Object> payMoney(@RequestParam String orderId){
        User currUser = securityUtil.getCurrUser();
        HospitalOrder ho = iHospitalOrderService.getById(orderId);
        if(ho == null) {
            return ResultUtil.error("挂号单不存在");
        }
        // BUG-003 校验订单归属，防止越权操作他人订单
        if(!Objects.equals(ho.getUserId(),currUser.getId()) && !isAdmin(currUser)) {
            return ResultUtil.error("无权操作该订单");
        }
        // BUG-004 订单状态校验，防止重复付款、已取消订单付款
        if(ho.getMoneyFlag() > 0) {
            return ResultUtil.error("该订单已付款,请勿重复付款");
        }
        if(ho.getStatus() != 0) {
            return ResultUtil.error("该订单已取消,无法付款");
        }
        ho.setMoneyFlag(1);
        iHospitalOrderService.saveOrUpdate(ho);
        return ResultUtil.success("付款成功");
    }

    @RequestMapping(value = "/noneOrder", method = RequestMethod.POST)
    @ApiOperation(value = "取消挂号")
    public Result<Object> noneOrder(@RequestParam String orderId){
        User currUser = securityUtil.getCurrUser();
        HospitalOrder ho = iHospitalOrderService.getById(orderId);
        if(ho == null) {
            return new ResultUtil<Object>().setErrorMsg("挂号单不存在");
        }
        // BUG-003 校验订单归属，防止越权取消他人订单
        if(!Objects.equals(ho.getUserId(),currUser.getId()) && !isAdmin(currUser)) {
            return new ResultUtil<Object>().setErrorMsg("无权操作该订单");
        }
        // BUG-004 订单状态校验，防止重复取消、已付款订单直接取消（管理员退款场景除外）
        if(ho.getStatus() != 0) {
            return new ResultUtil<Object>().setErrorMsg("该订单已取消,请勿重复取消");
        }
        if(ho.getMoneyFlag() > 0 && !isAdmin(currUser)) {
            return new ResultUtil<Object>().setErrorMsg("该订单已付款,如需取消请联系管理员处理退款");
        }
        ho.setStatus(1);
        iHospitalOrderService.saveOrUpdate(ho);
        // BUG-001 取消预约后恢复号源，使其他患者可再次预约（与订单状态同一事务）
        if(!ZwzNullUtils.isNull(ho.getOrderId())) {
            iDoctorSchedulingService.update(new UpdateWrapper<DoctorScheduling>()
                    .set("order_flag",0)
                    .eq("id",ho.getOrderId()));
        }
        return ResultUtil.success("取消成功");
    }

    @RequestMapping(value = "/addOrder", method = RequestMethod.POST)
    @ApiOperation(value = "新增挂号")
    public Result<Object> addOrder(@RequestParam String orderId){
        User currUser = securityUtil.getCurrUser();
        DoctorScheduling ds = iDoctorSchedulingService.getById(orderId);
        if(ds == null) {
            return ResultUtil.error("号源不存在");
        }
        // BUG-009 校验重复预约（同一患者对同一号源的未取消订单）
        QueryWrapper<HospitalOrder> dupQw = new QueryWrapper<>();
        dupQw.eq("user_id",currUser.getId());
        dupQw.eq("order_id",orderId);
        dupQw.eq("status",0);
        if(iHospitalOrderService.count(dupQw) > 0) {
            return ResultUtil.error("您已预约过该号源,请勿重复预约");
        }
        Doctor doctor = iDoctorService.getById(ds.getDoctorId());
        if(doctor == null) {
            return ResultUtil.error("医生不存在");
        }
        // BUG-002 通过原子 UPDATE 抢占号源（WHERE order_flag=0），杜绝并发超卖
        boolean grabbed = iDoctorSchedulingService.update(new UpdateWrapper<DoctorScheduling>()
                .set("order_flag",1)
                .eq("id",orderId)
                .eq("order_flag",0));
        if(!grabbed) {
            return ResultUtil.error("您手慢拉,该号已被别人预约!");
        }
        HospitalOrder ho = new HospitalOrder();
        ho.setUserId(currUser.getId());
        ho.setUserName(currUser.getNickname());
        ho.setOrderId(ds.getId());
        ho.setNumber(ds.getNumber());
        ho.setStep(ds.getStep());
        ho.setDateTime(ds.getDate());
        ho.setDoctorId(ds.getDoctorId());
        ho.setDoctorName(ds.getDoctorName());
        ho.setMoneyData(doctor.getOrderMoney());
        iHospitalOrderService.saveOrUpdate(ho);
        return ResultUtil.success("预约成功!");
    }

    @RequestMapping(value = "/getAll", method = RequestMethod.GET)
    @ApiOperation(value = "查询所有挂号信息")
    public Result<List<HospitalOrder>> getAll(){
        // BUG-005 非管理员仅能查询本人订单，防止越权获取他人订单
        User currUser = securityUtil.getCurrUser();
        QueryWrapper<HospitalOrder> qw = new QueryWrapper<>();
        if(!isAdmin(currUser)) {
            qw.eq("user_id",currUser.getId());
        }
        return new ResultUtil<List<HospitalOrder>>().setData(iHospitalOrderService.list(qw));
    }

    @RequestMapping(value = "/getByPage", method = RequestMethod.GET)
    @ApiOperation(value = "查询挂号信息")
    public Result<IPage<HospitalOrder>> getByPage(PageVo page){
        // BUG-005 非管理员仅能查询本人订单，防止越权获取他人订单
        User currUser = securityUtil.getCurrUser();
        QueryWrapper<HospitalOrder> qw = new QueryWrapper<>();
        if(!isAdmin(currUser)) {
            qw.eq("user_id",currUser.getId());
        }
        return new ResultUtil<IPage<HospitalOrder>>().setData(iHospitalOrderService.page(PageUtil.initMpPage(page),qw));
    }

    @RequestMapping(value = "/insertOrUpdate", method = RequestMethod.POST)
    @ApiOperation(value = "增改挂号信息")
    public Result<HospitalOrder> saveOrUpdate(HospitalOrder hospitalOrder){
        if(iHospitalOrderService.saveOrUpdate(hospitalOrder)){
            return new ResultUtil<HospitalOrder>().setData(hospitalOrder);
        }
        return ResultUtil.error();
    }

    @RequestMapping(value = "/delByIds", method = RequestMethod.POST)
    @ApiOperation(value = "删除挂号信息")
    public Result<Object> delAllByIds(@RequestParam String[] ids){
        for(String id : ids){
            iHospitalOrderService.removeById(id);
        }
        return ResultUtil.success();
    }
}
