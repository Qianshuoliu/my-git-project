## 这是一个临时练习python一些语法的文件

def sum_even(n):
    total = 0
    for i in range(1,n+1): 
        if(i % 2 == 0): 
            total += i
    return total
print(sum_even(10))