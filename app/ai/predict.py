# predict.py
import torch
import torchvision.models as models
import torchvision.transforms as transforms
from PIL import Image
from labels import labels

# ---------------------
# 第一步：加载预训练模型 ResNet50
# ---------------------
model = models.resnet50(pretrained=True)
model.eval()  # 切换到测试模式

# ---------------------
# 第二步：图片预处理
# ---------------------
transform = transforms.Compose([
    transforms.Resize((224, 224)),
    transforms.ToTensor(),
    transforms.Normalize(mean=[0.485, 0.456, 0.406], std=[0.229, 0.224, 0.225])
])


# ---------------------
# 第三步：定义识别函数
# ---------------------
def predict_image(image_path):
    # 打开图片
    img = Image.open(image_path).convert("RGB")

    # 处理图片
    img_tensor = transform(img).unsqueeze(0)

    # 预测
    with torch.no_grad():
        outputs = model(img_tensor)
        _, predicted = torch.max(outputs, 1)

    # 获取类别
    label_id = predicted.item()
    label_name = labels[label_id]

    print(f"识别结果：{label_name}")
    return label_name


# ---------------------
# 第四步：测试（第一步就跑这个！）
# ---------------------
if __name__ == "__main__":
    # 随便放一张苹果/香蕉/胡萝卜图片
    predict_image("test2.png")