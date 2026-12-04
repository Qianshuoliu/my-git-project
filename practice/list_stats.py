def main():
    raw_data = input("请输入一串数字（用逗号隔开）: ")
    str_list = raw_data.split(",")
    numbers = []
    for item in str_list:
        if item.strip() == "":
            continue
        num = float(item)
        numbers.append(num)
        # 如果用户什么都没输，或者只输了个空格
    if len(numbers) == 0:
        print("你没有输入任何有效数字！")
        return # return 的意思是直接结束 main 函数，不再往下执行
    # print(numbers)
    print(f"个数: {len(numbers)}")
    print(f"总和: {sum(numbers)}")
    print(f"最大值:{max(numbers)}")
    print(f"最小值:{min(numbers)}")
    print(f"平均值:{sum(numbers) / len(numbers)}")
    print(f"中位数: {statistics.median(numbers)}")



if __name__ == "__main__":
    main()