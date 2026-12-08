import random

def main():
    answer = random.randint(1, 100)
    for i in range(1,8):
        guess = int(input("请输入一个你认为可能的数："))
        if guess > answer:
            print("太大了")
        elif guess == answer:
            print("恭喜你猜对了！")
            break
        elif guess < answer:
            print("太小了")
    else:
            print("七次机会已经全部用完！正确答案是：",answer)

if __name__ == "__main__":
    main()