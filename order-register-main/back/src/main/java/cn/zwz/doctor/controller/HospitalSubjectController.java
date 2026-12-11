package cn.zwz.doctor.controller;

import cn.zwz.basics.baseVo.PageVo;
import cn.zwz.basics.baseVo.Result;
import cn.zwz.basics.utils.PageUtil;
import cn.zwz.basics.utils.ResultUtil;
import cn.zwz.data.utils.ZwzNullUtils;
import cn.zwz.doctor.entity.HospitalSubject;
import cn.zwz.doctor.service.IHospitalSubjectService;
import com.baomidou.mybatisplus.core.conditions.query.QueryWrapper;
import com.baomidou.mybatisplus.core.metadata.IPage;
import io.swagger.annotations.Api;
import io.swagger.annotations.ApiOperation;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.web.bind.annotation.*;
import org.springframework.transaction.annotation.Transactional;

import java.util.List;

/**
 * @author 郑为中
 */
@RestController
@Api(tags = "科室管理")
@RequestMapping("/zwz/hospitalSubject")
@Transactional
public class HospitalSubjectController {

    @Autowired
    private IHospitalSubjectService iHospitalSubjectService;

    @RequestMapping(value = "/getAll", method = RequestMethod.GET)
    @ApiOperation(value = "查询所有科室")
    public Result<List<HospitalSubject>> getAll(){
        return new ResultUtil<List<HospitalSubject>>().setData(iHospitalSubjectService.list());
    }

    @RequestMapping(value = "/getByPage", method = RequestMethod.GET)
    @ApiOperation(value = "查询科室")
    public Result<IPage<HospitalSubject>> getByPage(@ModelAttribute HospitalSubject subject,@ModelAttribute PageVo page){
        QueryWrapper<HospitalSubject> qw = new QueryWrapper<>();
        if(!ZwzNullUtils.isNull(subject.getSubName())) {
            qw.like("sub_name",subject.getSubName());
        }
        if(!ZwzNullUtils.isNull(subject.getSubCode())) {
            qw.like("sub_code",subject.getSubCode());
        }
        return new ResultUtil<IPage<HospitalSubject>>().setData(iHospitalSubjectService.page(PageUtil.initMpPage(page),qw));
    }

    @RequestMapping(value = "/insertOrUpdate", method = RequestMethod.POST)
    @ApiOperation(value = "新增修改科室")
    public Result<HospitalSubject> saveOrUpdate(HospitalSubject hospitalSubject){
        // BUG-011 修复：科室名称、科室代码必填校验
        if(ZwzNullUtils.isNull(hospitalSubject.getSubName())) {
            return ResultUtil.error("科室名称不能为空");
        }
        if(ZwzNullUtils.isNull(hospitalSubject.getSubCode())) {
            return ResultUtil.error("科室代码不能为空");
        }
        // BUG-012 修复：科室名称/代码查重（编辑时排除自身）
        QueryWrapper<HospitalSubject> nameQw = new QueryWrapper<>();
        nameQw.eq("sub_name",hospitalSubject.getSubName());
        if(!ZwzNullUtils.isNull(hospitalSubject.getId())) {
            nameQw.ne("id",hospitalSubject.getId());
        }
        if(iHospitalSubjectService.count(nameQw) > 0) {
            return ResultUtil.error("科室名称已存在");
        }
        QueryWrapper<HospitalSubject> codeQw = new QueryWrapper<>();
        codeQw.eq("sub_code",hospitalSubject.getSubCode());
        if(!ZwzNullUtils.isNull(hospitalSubject.getId())) {
            codeQw.ne("id",hospitalSubject.getId());
        }
        if(iHospitalSubjectService.count(codeQw) > 0) {
            return ResultUtil.error("科室代码已存在");
        }
        // BUG-013 修复：科室介绍超长校验（实体 @Length(max=1024) 原本因缺少 @Valid 未生效）
        if(hospitalSubject.getAbout() != null && hospitalSubject.getAbout().length() > 1024) {
            return ResultUtil.error("科室介绍不能超过1024个字符");
        }
        if(iHospitalSubjectService.saveOrUpdate(hospitalSubject)){
            return new ResultUtil<HospitalSubject>().setData(hospitalSubject);
        }
        return ResultUtil.error();
    }

    @RequestMapping(value = "/delByIds", method = RequestMethod.POST)
    @ApiOperation(value = "删除科室")
    public Result<Object> delAllByIds(@RequestParam String[] ids){
        for(String id : ids){
            iHospitalSubjectService.removeById(id);
        }
        return ResultUtil.success();
    }
}
