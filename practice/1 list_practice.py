students = ["张三","李四","王五"]

print(students[0])
print(len(students))
print(students[-1])

students.append("赵六")
print(students)

students.insert(0,"小明")
print(students)

students[3] = "王小五"
print(students)

students.pop(1)
print(students)

scores = [88,95,70,100]

scores.sort()
print(scores)

scores.sort(reverse=True)
print(scores)

new_students = ["小红","小刚"]
students.extend(new_students)
print(students)
print(students[0:3])

