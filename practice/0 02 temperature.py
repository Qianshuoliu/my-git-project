def c_to_f(c):
    """摄氏度转华氏度"""
    return c * 9/5 + 32

def f_to_c(f):
    """华氏度转摄氏度"""
    return (f - 32) * 5/9

def main():
    choice = input("请选择(1/2): ")
    if choice == "1":
        num = float(input("请输入温度值："))
        # print(c_to_f(num))
        print(f"{num}°C = {c_to_f(num):.2f}°F")
    if choice == "2":
        num = float(input("请输入温度值："))
        print(f"{num}°F= {f_to_c(num):.2f}°C")

if __name__ == "__main__":
    main()

