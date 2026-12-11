coordinate = (116.4,39.9)
print(coordinate)
print(coordinate[0])

# coordinate[0] = 120.0  # 会报错，元组确定下来就不可以修改了
# print(coordinate[0])


print(coordinate.count(116.4))  # 统计某个元素在容器里出现的次数。
print(coordinate.index(39.9))   # 查找某个元素在容器里的索引（位置）
