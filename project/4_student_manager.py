# 导入标准库（这里其实不需要额外导入，因为用的都是内置函数）

def add_student(students):
    """功能1:录入学生信息并存入列表"""
    # 1. 获取学生姓名
    name = input("请输入学生姓名: ")

    # 2. 获取成绩字符串，并按照英文逗号切分成列表
    grade_input = input("请输入该学生的三门成绩(用,隔开): ")
    str_scores = grade_input.split(",")

    # 3. 准备一个空列表，用来装转换后的数字成绩
    scores = []
    for s in str_scores:
        try:
            # 尝试把字符串转换成浮点数，并去掉前后的空格
            score = float(s.strip())
            scores.append(score)
        except ValueError:
            # 如果转换失败（比如用户输入了字母），说明输入无效
            print(f"成绩'{s}'输入无效，已经取消录入！")
            return  # 直接结束当前函数，退回主菜单，不录入该学生

    # 4. 把姓名和成绩打包成一个字典
    student_info = {"name": name, "scores": scores}
    # 5. 把这个字典追加到全班的 students 大列表中
    students.append(student_info)
    print(f"成功录入学生:{name}")


def query_student(students):
    """功能2:根据姓名查询特定学生的成绩"""
    target_name = input("请输入要查询的学生姓名: ")
    
    # 遍历全班学生列表
    for student in students:
        # 如果找到了匹配的名字
        if student["name"] == target_name:
            print(f"查询成功!,{target_name}的成绩为:{student['scores']}")
            break  # 找到后就刹车，跳出循环，不再继续找后面的了
    else:
        # 💡 知识点：for...else 语法。只有当 for 循环正常结束（即没有被 break 打断）时，才会执行这里的 else
        print(f"查无此人:{target_name}不在系统中。")


def show_stats(students):
    """功能3:统计全班总人数、平均分、最高分和最低分"""
    all_scores = []
    
    # 双层循环：外层遍历每个学生，内层遍历该学生的所有成绩
    for student in students:
        for score in student["scores"]:
            all_scores.append(score)  # 把所有人的成绩都塞进一个大列表里
            
    # 如果大列表为空，说明根本没有录入过成绩
    if len(all_scores) == 0:
        print("暂无数据！")
        return  # 结束函数
    
    # 计算并打印统计结果
    print("总人数为:", len(students))
    print("全班总平均分:", sum(all_scores) / len(all_scores))
    print(f"全班最高分: {max(all_scores)}")
    print(f"全班最低分: {min(all_scores)}")


def main():
    """主控制函数：负责菜单循环和功能分发"""
    # 准备一个空列表存数据，用来装全班同学的数据
    students = []

    # 开启无限循环，让菜单一直显示，直到用户选择退出
    while True:
        # 打印菜单选项
        print("\n1.录入 2.查询 3.统计 4.退出")

        # 接收用户的输入
        choice = input("请选择: ")

        # 根据用户的输入，分发到不同的功能函数
        if choice == "1":
            add_student(students)
        elif choice == "2":
            query_student(students)
        elif choice == "3":
            show_stats(students)
        elif choice == "4":
            print("bye!")
            break  # 跳出 while 循环，结束程序
        else:
            print("输入错误！")


# 标准程序入口：如果直接运行此脚本，则执行 main 函数
if __name__ == "__main__":
    main()