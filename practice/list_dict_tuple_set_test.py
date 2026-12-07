grade = [88, 95, 88, 70, 100, 95]
unique_grade = set(grade)
new_grade = []
for i in unique_grade:
    new_grade.append(i)
print(new_grade)

new_grade.sort(reverse=True)
print(new_grade)

result = {"状元": new_grade[0], "榜眼": new_grade[-1]}
print(result)

school_info = ("清华大学", "计算机系")
print(result.get("探花","无人上榜"))

