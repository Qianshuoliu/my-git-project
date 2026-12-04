import statistics  # 导入标准库，用于计算中位数等高级统计

def main():
    raw_data = input("请输入一串数字（用逗号隔开）: ")
    
    # split(","): 字符串方法，按逗号把长字符串切分成一个列表（如 ["1", " 2", " 3"]）
    str_list = raw_data.split(",")
    
    numbers = []  # 初始化一个空列表，用来装真正的数字
    
    for item in str_list:
        # strip(): 去除字符串头尾的空格或换行符
        # 判断如果去掉空格后是空的，说明用户多敲了逗号（如 "1,,2"），直接跳过
        if item.strip() == "":
            continue
            
        # float(): 把数字字符串转换为浮点数（小数）
        num = float(item)
        
        # append(): 列表方法，把转换好的数字塞进 numbers 列表的末尾
        numbers.append(num)
        
    # len(): 获取列表的长度（即用户到底输入了几个数字）
    if len(numbers) == 0:
        print("你没有输入任何有效数字！")
        return  # return 会直接结束 main 函数，不再执行下面的打印
        
    # 格式化输出统计结果：
    # len(numbers): 元素个数
    # sum(numbers): 计算列表中所有数字的总和
    # max(numbers): 找出列表中的最大值
    # min(numbers): 找出列表中的最小值
    print(f"个数: {len(numbers)}")
    print(f"总和: {sum(numbers)}")
    print(f"最大值: {max(numbers)}")
    print(f"最小值: {min(numbers)}")
    print(f"平均值: {sum(numbers) / len(numbers)}")
    
    # statistics.median(): statistics 库里的函数，专门用来找中位数
    print(f"中位数: {statistics.median(numbers)}")

# 程序的入口点：如果直接运行此文件，就执行 main() 函数
if __name__ == "__main__":
    main()