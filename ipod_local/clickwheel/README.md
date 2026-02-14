# 点击轮输入（树莓派）

在树莓派上使用实体 iPod 点击轮时，请使用上级目录 `Sample/clickwheel/click.c` 编译并运行：

```bash
# 安装 pigpio 后
gcc -Wall -pthread -o click click.c -lpigpio -lrt
sudo ./click
```

该程序会向 127.0.0.1:9090 发送 UDP 数据包，与 frontend 的输入层兼容。  
PC 上无需运行 click，使用键盘映射即可。
