def add_student(students):
    # 获取学生姓名
    name = input("请输入学生姓名: ")

    # 获取学生成绩字符串并切分
    grade_input = input("请输入该学生的三门成绩(用，隔开): ")
    str_scores = grade_input.split(",")

    # 准备一个空列表，用来装转换后的数字成绩
    scores = []
    for s in str_scores:
        try:
            # 尝试转换，并用strip()去掉多余的空格
            score = float(s.strip())
            scores.append(score)
        except ValueError:
            print(f"成绩'{s}'输入无效，已经取消录入！")
            return # 跳出主函数，回主菜单
    student_info = {"name":name,"scores":scores}
    students.append(student_info)
    print(f"成功录入学生:{name}")

def query_student(students):
    target_name = input("请输入要查询的学生姓名: ")
    for student in students:
        if student["name"] == target_name:
            print(f"查询成功!,{target_name}的成绩为:{student['scores']}")
            break
    else:
            print(f"查无此人:{target_name}不在系统中。")

def show_stats(students):
    all_scores = []
    for student in students:
        for score in student["scores"]:
            all_scores.append(score)
    if len(all_scores) == 0:
        print("暂无数据！")
        return
    else:
        print("总人数为:",len(students))
        print("全班总平均分:",sum(all_scores) / len(all_scores))
        print(f"全班最高分: {max(all_scores)}")
        print(f"全班最低分: {min(all_scores)}")
        return


def main():
    # 准备一个空列表存数据,用来装全班同学的数据
    students = []

    # 开启无限循环
    while True:
        # 打印菜单选项
        print("1.录入 2.查询 3.统计 4.退出")

        # 接收输入
        choice = input("请选择: ")

        # 判断
        if choice == "1":
            add_student(students)
        elif choice == "2":
            query_student(students)
        elif choice == "3":
            show_stats(students)
        elif choice == "4":
            print("bye!")
            break
        else:
            print("输入错误！")



if __name__ == "__main__":
    main()