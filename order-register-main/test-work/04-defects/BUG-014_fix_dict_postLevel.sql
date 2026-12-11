-- BUG-014 修复：医生管理「职称」下拉引用的字典 postLevel 不存在
-- 现象：打开医生新增/编辑表单报「字典 postLevel 不存在」，职称无选项
-- 修复：向 a_dict / a_dict_data 补充职称字典数据
-- 注：该脚本已于 2026-11-09 在本地库执行过（id 见下），脚本已改为幂等写法，可安全重复执行

INSERT INTO `a_dict` (`id`, `create_by`, `create_time`, `del_flag`, `description`, `title`, `type`, `sort_order`)
SELECT 900000000000000001, 'admin', '2022-09-12 00:00:00', 0, '医生职称', '职称', 'postLevel', 4.00
WHERE NOT EXISTS (SELECT 1 FROM `a_dict` WHERE `type` = 'postLevel');

INSERT INTO `a_dict_data` (`id`, `create_by`, `create_time`, `del_flag`, `description`, `dict_id`, `sort_order`, `status`, `title`, `value`)
SELECT 900000000000000011, 'admin', '2022-09-12 00:00:00', 0, '', 900000000000000001, 0.00, 0, '主任医师', '主任医师'
WHERE NOT EXISTS (SELECT 1 FROM `a_dict_data` WHERE `dict_id` = 900000000000000001 AND `title` = '主任医师');

INSERT INTO `a_dict_data` (`id`, `create_by`, `create_time`, `del_flag`, `description`, `dict_id`, `sort_order`, `status`, `title`, `value`)
SELECT 900000000000000012, 'admin', '2022-09-12 00:00:00', 0, '', 900000000000000001, 1.00, 0, '副主任医师', '副主任医师'
WHERE NOT EXISTS (SELECT 1 FROM `a_dict_data` WHERE `dict_id` = 900000000000000001 AND `title` = '副主任医师');

INSERT INTO `a_dict_data` (`id`, `create_by`, `create_time`, `del_flag`, `description`, `dict_id`, `sort_order`, `status`, `title`, `value`)
SELECT 900000000000000013, 'admin', '2022-09-12 00:00:00', 0, '', 900000000000000001, 2.00, 0, '主治医师', '主治医师'
WHERE NOT EXISTS (SELECT 1 FROM `a_dict_data` WHERE `dict_id` = 900000000000000001 AND `title` = '主治医师');

INSERT INTO `a_dict_data` (`id`, `create_by`, `create_time`, `del_flag`, `description`, `dict_id`, `sort_order`, `status`, `title`, `value`)
SELECT 900000000000000014, 'admin', '2022-09-12 00:00:00', 0, '', 900000000000000001, 3.00, 0, '住院医师', '住院医师'
WHERE NOT EXISTS (SELECT 1 FROM `a_dict_data` WHERE `dict_id` = 900000000000000001 AND `title` = '住院医师');
