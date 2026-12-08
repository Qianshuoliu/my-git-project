"""set:无序（不能通过 [0] 访问）、不重复、使用大括号 {}（注意：没有冒号，有冒号就是字典）、可变（能增删，但不能改）"""
nums = [1, 2, 2, 3, 3, 3, 4]
unique_nums = set(nums)
print(unique_nums)

unique_nums.add(5)
print(unique_nums)

unique_nums.remove(1)
print(unique_nums)

stu1 = {"python","java","c++"}
stu2 = {"python","go","c++"}

print(f"交集:{stu1 & stu2}")
print(f"并集:{stu1 | stu2}")
print(f"补集(差集):{stu1 - stu2}")
