```mermaid
flowchart TD
    A[用户输入URL] --> B{检查本地缓存}
    B -->|缓存命中| C[返回IP地址]
    B -->|缓存未命中| D[递归查询DNS服务器]
    D --> E[根域名返回顶级域名地址]
    E --> F[查询顶级域名服务器]
    F --> G[顶级域名返回权威域名]
    G --> H[查询权威域名服务器]
    H --> I[返回IP地址]
    I --> C
```

查询本地缓存---如果有，直接返回
            --- 否则，继续查询
            递归查询dns服务器,
            根域名返回顶级域名的地址
            查询顶级域名.顶级域名返回权威域名
            查询权威域名.顶级域名返回IP地址
```mermaid
flowchart TD
    A[获得IP地址] --> B[TCP三次握手]
    B --> C[发送SYN报文]
    C --> D[等待SYN-ACK回复]
    D --> E[发送ACK报文]
    E --> F[连接建立成功]
```

通过TCP三次握手建立连接
发送syn报文,等待服务器回复syn-ack报文
发送ack报文,等待服务器回复ack报文
发送ack报文
连接建立成功
```mermaid
flowchart TD
    A[TCP连接建立] --> B[TLS握手]
    B --> C[发送随机数A和TLS版本]
    C --> D[服务器回复随机数B和证书]
    D --> E{证书验证}
    E -->|有效| F[加密pre_master_secret]
    E -->|无效| G[握手失败]
    F --> H[服务器解密pre_master]
    H --> I[协商生成会话密钥]
    I --> J[建立TLS连接]
```

tls握手
首先发送随机数a,和tls版本
服务器端回复随机数B和签名证书
浏览器验证证书,如果证书有效,则继续握手,使用证书的公钥加密随机数pre_master_secret,并发送给服务器端
服务器使用自己的私钥解密pre_master,双方使用随机数A,B,pre-master协商生成会话密钥。
建立tls连接
```mermaid
flowchart TD
    A[TLS连接建立] --> B[发送HTTP请求]
    B --> C[服务器回复HTTP响应]
    C --> D[浏览器渲染页面]
```

发送http请求
服务器回复http响应
浏览器渲染页面