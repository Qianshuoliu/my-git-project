import numpy as np

# 一维数组
a = np.array([1, 2, 3])
print(a)

# 二维数组（列表里套列表）
b = np.array([[1, 2, 3], [4, 5, 6]])
print(b)

# 创建全 0 数组（参数是形状，比如 2 行 3 列）
zeros_arr = np.zeros((2, 3))
print(zeros_arr)

# 创建全 1 数组
ones_arr = np.ones((2, 3))
print(ones_arr)

# 创建从 0 到 9 的整数序列（类似 range，但是是数组）
range_arr = np.arange(10)
print(range_arr)

# 看看二维数组 b 的形状
print(b.shape)   # 应该输出 (2, 3)，表示 2 行 3 列
print(b.ndim)    # 输出维度数，应该是 2
print(b.size)    # 输出元素总数，应该是 6

a = np.array([0, 10, 20, 30, 40, 50])
print(a[2])      # 取索引 2 的元素 (20)
print(a[1:4])    # 切片：从索引 1 到 4（不含 4），即 [10, 20, 30]
print(a[::2])    # 步长切片：从头到尾，每隔 2 个取一个 [0, 20, 40]  [起始位置 : 结束位置 : 步长]
print(a[2:])   # 输出 [20, 30, 40, 50]
print(a[2::2])  #[20,40]
print(a[-2:])  # 起始位置写负数，代表“从倒数第几个开始” [40, 50]

b = np.array([[ 0,  1,  2,  3],
              [10, 11, 12, 13],
              [20, 21, 22, 23]])

print(b[0, 1])       # 第 0 行，第 1 列的元素 (1)
print(b[1])          # 只写一个数字，代表取整整行 [10, 11, 12, 13]
print(b[:, 1])       # 冒号代表所有行。取第 1 列的所有元素 [ 1, 11, 21]
print(b[0:2, 1:3])   # 取前两行(0,1)，前两列的后部分(1,2)的子矩阵

c = np.arange(10)
slice_c = c[2:5]      # 取一个切片（视图）
slice_c[0] = 999      # 修改切片里的第一个数
print(c)              # 你会发现，原数组里的 2 也变成了 999！

# 如果你想要一份真正的、互不影响的副本，必须用 .copy()
d = np.arange(10)
slice_d = d[2:5].copy() # 拷贝出一份新的
slice_d[0] = 999
print(d)                # 原数组 d 不会受到影响