goods = {"name":"苹果","price":5.5,"stock":100}    #给 5.5 和 100 加了双引号，这让它们变成了字符串（文本），而不是数字
print(goods["price"])
print(goods.get("color"))

goods["color"] = "red"
goods["price"] = "4.9"
print(goods)

goods.pop("stock")
print(goods)

for key in goods.keys():
    print(f"key is {key}")

for value in goods.values():
    print(f"value is {value}")

for key , value in goods.items():
    print(f"key is {key}, value is {value}")