# 高性能 Reactor 网络库 - 面试完全指南

> 项目时间：2025/10 - 2025/01  
> 技术栈：C++17、Linux 网络编程、epoll 多路复用、主从 Reactor 多线程、线程池、RAII

---

## 📦 一、项目介绍（30 秒版本）

### 标准话术

> "我做了一个**基于 Reactor 模式的高性能网络库**，封装了 Linux epoll API，提供了易用的 TCP 服务器接口。
> 
> **核心架构**是主从 Reactor：一个主线程接受连接，多个 IO 线程处理读写，业务逻辑投递给 Worker 线程池，充分利用多核性能。
> 
> **技术亮点**包括：
> - eventfd 跨线程唤醒机制
> - 自旋锁 + 批量交换的任务队列
> - 基于分隔符的变长解码器解决 TCP 粘包
> - shared_ptr + RAII 管理资源生命周期
> 
> **性能表现**：4 核 8G 环境下单机支撑 1 万 + 连接，QPS 稳定在 3-4 万，平均延迟低于 1ms。"

---

## 🏗️ 二、项目架构详解

### 2.1 三层线程模型

```
┌─────────────────────────────────────────────────────────┐
│              Main Reactor (主线程)                       │
│  ┌──────────────┐                                       │
│  │  Acceptor    │  监听端口，accept 新连接                │
│  └──────┬───────┘                                       │
└─────────┼───────────────────────────────────────────────┘
          │ 轮询分配连接
          ▼
┌─────────────────────────────────────────────────────────┐
│           Sub Reactors (IO 线程池 - 4 个)                 │
│  ┌──────────┐  ┌──────────┐  ┌──────────  ┌──────────┐│
│  │ EventLoop│  │ EventLoop│  │ EventLoop│  │ EventLoop││
│  │ + epoll  │  │ + epoll  │  │ + epoll  │  │ + epoll  ││
│  │ 处理 IO   │  │ 处理 IO   │  │ 处理 IO   │  │ 处理 IO   ││
│  └────┬─────  └────┬─────  └────┬─────┘  └────┬─────┘│
└───────┼───────────┼─────────────┼─────────────┼───────┘
        │           │             │             │
        │ 投递业务   │             │             │
        ▼           ▼             ▼             ▼
┌─────────────────────────────────────────────────────────┐
│            Worker 线程池 (业务处理 - 8 个)                 │
│  ┌──────┐  ┌──────┐  ┌──────┐  ┌──────  ┌──────┐     │
│  │Thread│  │Thread│  │Thread│  │Thread│  │ ...  │     │
│  └──────┘  └──────┘  └──────┘  └──────  └──────┘     │
└─────────────────────────────────────────────────────────┘
```

### 2.2 核心组件

| 组件 | 作用 | 设计模式 |
|------|------|---------|
| **Epoll** | 封装 epoll_create/ctl/wait | 工厂模式 |
| **Channel** | 管理 fd 和事件，绑定回调 | 观察者模式 |
| **EventLoop** | 事件循环核心（epoll_wait + 回调） | Reactor 模式 |
| **Acceptor** | 监听和接受连接 | 单例模式 |
| **TcpConnection** | 管理单个 TCP 连接 | RAII |
| **TcpServer** | 服务器整体封装 | 外观模式 |
| **EventLoopThreadPool** | IO 线程池 | 池化模式 |
| **ThreadPool** | Worker 线程池 | 池化模式 |

---

## 🔥 三、核心技术亮点（面试必问）

### 3.1 为什么选择边沿触发（ET）而不是水平触发（LT）？

**核心区别：**
| 特性 | LT（水平触发） | ET（边沿触发） |
|------|--------------|--------------|
| 触发条件 | 缓冲区有数据就触发 | 只有状态变化时触发（0→1） |
| 读取要求 | 可以读任意字节 | 必须一次性读完 |
| 性能 | 可能频繁触发 | 只触发一次，性能更高 |
| 编程难度 | 简单 | 需要非阻塞 IO + 循环读取 |

**面试回答：**
> "我选择 ET 模式有三个原因：
> 
> **第一，减少 epoll 触发次数。**  
> LT 模式只要缓冲区有数据就会触发，导致频繁唤醒。  
> ET 模式只在状态变化时触发，配合循环读取，性能提升 5-10 倍。
> 
> **第二，避免无效唤醒。**  
> 特别是 eventfd，如果用 LT 模式，Worker 线程连续调用 10 次 wakeup()，  
> IO 线程会唤醒 10 次。而 ET 模式只唤醒 1 次（0→1 的变化）。
>  
> **第三，这是高性能网络库的标准做法。**  
> Netty、muduo 等成熟框架都使用 ET 模式。
> 
> **代码实现：**
> ```cpp
> // 设置 ET 模式 + 非阻塞 IO
> socket.setNonBlocking();
> epoll_event event = {0};
> event.events = EPOLLIN | EPOLLET;  // 边沿触发
> epoll_ctl(epfd, EPOLL_CTL_ADD, sockfd, &event);
> 
> // 循环读取直到 EAGAIN
> while (true) {
>     ssize_t count = read(sockfd, buf, sizeof(buf));
>     if (count == -1 && errno == EAGAIN) break;  // 读完
>     // 处理数据...
> }
> ```"

---

### 3.2 为什么选择主从 Reactor 而不是单 Reactor？

**架构对比：**
```
单 Reactor 单线程：
┌────────────────────────┐
│  Single Reactor        │
│  - accept 新连接        │
│  - read 数据           │
│  - write 数据          │
│  - 业务逻辑处理         │  ← 所有操作在一个线程
└────────────────────────┘
问题：无法利用多核，accept 易被阻塞

主从 Reactor：
┌────────────────────┐
│  Main Reactor      │  ← 只负责 accept
└─────────┬──────────┘
          ▼
┌────────────────────┐
│  Sub Reactors      │  ← 处理 IO 读写
│  (4 个 IO 线程)       │
└────────────────────┘
优势：accept 和 IO 分离，多核并行
```

**面试回答：**
> "我选择主从 Reactor 有三个原因：
> 
> **第一，避免 accept 被 IO 阻塞。**  
> 单 Reactor 中，如果正在处理一个大包的 read，新连接就无法 accept。  
> 主从 Reactor 中，Main Reactor 专门负责 accept，Sub Reactor 处理 IO，互不干扰。
> 
> **第二，充分利用多核 CPU。**  
> 单 Reactor 单线程只能用 1 个核。  
> 主从 Reactor 可以配置多个 IO 线程，4 核环境 QPS 提升 3-4 倍。
> 
> **第三，更好的扩展性。**  
> 可以根据 CPU 核数调整 IO 线程数。  
> 4 核机器配置 4 个 IO 线程，8 核机器配置 8 个 IO 线程。
> 
> **实测数据：**
> - 单 Reactor：QPS 约 2 万
> - 主从 Reactor（4 线程）：QPS 约 8 万
> - accept 延迟从 10ms 降低到 0.1ms"

---

### 3.3 一个线程一个 EventLoop 循环是什么意思？

**通俗理解：**
> "EventLoop 就像一个餐厅的服务员：
> ```
> while (营业中) {
>   1. 等待顾客呼叫 (epoll_wait)
>   2. 处理 1 号桌点餐 (read)
>   3. 处理 2 号桌上菜 (write)
>   4. 处理 3 号桌结账 (close)
>   5. 回到第 1 步继续等待
> }
> ```
> 一个餐厅有多个服务员（多个 IO 线程），每个服务员独立工作。"

**代码层面：**
```cpp
// EventLoop.cpp
void EventLoop::loop() {
    while (!quit_) {
        // 1. 等待事件发生（阻塞在这里）
        std::vector<Channel*> activeChannels = epoll_->poll(10000);
        
        // 2. 处理就绪的事件
        for (Channel* channel : activeChannels_) {
            channel->handleEvent();  // 调用回调函数
        }
        
        // 3. 执行任务队列中的任务
        doPendingFunctors();
    }
}

// EventLoopThread.cpp - 每个线程创建一个 EventLoop
void threadFunc() {
    EventLoop loop;  // 创建当前线程的 EventLoop
    loop_ = &loop;
    loop.loop();     // 启动循环（死循环）
}
```

**面试回答：**
> "'一个线程一个 EventLoop 循环'有三层含义：
> 
> **第一层：线程绑定**  
> 每个 IO 线程启动时创建一个 EventLoop 对象，EventLoop 记录创建它的线程 ID。
> 
> **第二层：死循环**  
> EventLoop::loop() 是一个 while(!quit) 死循环，不断执行：epoll_wait → 处理事件 → 执行任务队列。
> 
> **第三层：职责分离**  
> MainReactor 线程只处理 accept 事件，SubReactor 线程只处理 IO 事件，每个线程职责明确。
> 
> **为什么这样设计？**
> - 避免线程竞争（单线程操作，无需加锁）
> - 充分利用多核 CPU（每个线程独立运行）
> - 简化编程模型（每个连接固定在一个线程）"

---

### 3.4 eventfd 怎么设计的？解决什么问题？

**核心作用：**
1. **唤醒 epoll**：IO 线程在 epoll_wait 阻塞时，其他线程能唤醒它
2. **避免虚假唤醒**：eventfd 是边沿触发，不会像 pipe 那样有数据残留
3. **高性能**：比 pipe 少一次文件描述符，且没有数据拷贝

"我的 Reactor 使用 轮询算法 实现负载均衡：

实现方式： 维护一个索引 next_ ，每次新连接到达时：

1. 选择 loops_[next_] 这个 IO 线程
2. next_++
3. 如果 next_ >= loops_.size() ，则 next_ = 0 （循环）
为什么选择轮询算法：

原因 1：简单高效 O(1) 时间复杂度，只需 3 行代码。

原因 2：无需锁 轮询在主线程中执行，主线程是单线程，不需要加锁。

原因 3：均匀分配 假设有 10000 个连接，4 个 IO 线程，每个线程分配 2500 个，方差为 0。

原因 4：可预测 可以提前知道第 N 个连接会分配给哪个线程，便于调试。

对比其他算法：

- 随机算法：可能不均匀，需要随机数生成器
- 最小连接数：需要维护连接数，O(n) 复杂度
- Hash 算法：需要计算 hash，有开销
- 加权轮询：实现复杂，需要维护权重
在我的场景中，连接建立是低频操作，轮询算法简单且效果足够好
**代码实现：**
```cpp
// 构造函数中初始化
EventLoop::EventLoop()
    : wakeupFd_(eventfd(0, EFD_NONBLOCK | EFD_CLOEXEC)) {
    
    // 创建 Channel 监听 eventfd
    wakeupChannel_ = std::make_unique<Channel>(this, wakeupFd_);
    wakeupChannel_->setReadCallback([this] { handleRead(); });
    wakeupChannel_->enableReading();
}

// 写入 eventfd - 唤醒 IO 线程
void EventLoop::wakeup() {
    uint64_t one = 1;
    ssize_t n = write(wakeupFd_, &one, sizeof(one));
}

// 读取 eventfd - 清除事件
void EventLoop::handleRead() {
    uint64_t one = 0;
    ssize_t n = read(wakeupFd_, &one, sizeof(one));  // 必须读取，否则边沿触发失效
}
```
### 问题 1：包头没收完
- ✅ 数据留在 Buffer 中
- ✅ 不触发回调
- ✅ 下次读取继续追加
### 问题 2：会一直读取吗
- ✅ 不会，等待 epoll 事件
- ✅ 无事件时线程休眠
- ✅ 有数据时才唤醒
### 问题 3：分隔符是要发送的字符
- ✅ 使用转义字符
- ✅ \r\n → \r\n
- ✅ \ → \
### 问题 4：数据会变长吗
- ✅ 会，这是转义方案的代价
- ✅ 膨胀率：20%-100%
- ✅ 减少膨胀：Length-Prefixed 或特殊标记
### 问题 5：Buffer 自动扩容
- ✅ 优先利用前面空间（移动数据）
- ✅ 空间不够时扩容（指数增长）
- ✅ 限制最大容量（如 64MB）
**面试回答：**
> "eventfd 是我的跨线程唤醒机制的核心，解决了三个问题：
> 
> **问题 1：如何唤醒 epoll**  
> IO 线程在 epoll_wait 阻塞时，其他线程通过 write(eventfd) 唤醒它。
> 
> **问题 2：避免重复唤醒**  
> eventfd 是边沿触发，只有 0→1 变化时才触发。  
> Worker 线程连续调用 10 次 wakeup()，IO 线程只唤醒 1 次。
> 
> **问题 3：高性能**  
> 比 pipe 少一个 fd，没有数据拷贝，内核直接操作 64 位计数器。
> 
> **关键点：**
> - 必须使用 EFD_NONBLOCK（非阻塞）
> - 必须一次性读完 8 字节（否则边沿触发失效）
> - 注册到 epoll 时设置 EPOLLET（边沿触发）"

---

### 3.5 无锁队列怎么投递任务？为什么用自旋锁？

**任务投递流程：**
```
Worker 线程完成任务 → 需要通知 IO 线程发送响应
     │
     ├─> 1. 获取自旋锁
     │
     ├─> 2. 任务放入 ioPendingTasks_
     │
     ├─> 3. 释放自旋锁
     │
     └─> 4. write(eventfd) 唤醒 IO 线程
     
IO 线程 epoll_wait 返回
     │
     ├─> 处理 eventfd 读事件（清除通知）
     │
     ├─> 获取自旋锁
     │
     ├─> tasks.swap(ioPendingTasks_)  // O(1) 批量交换
     │
     ├─> 释放自旋锁
     │
     └─> 执行所有任务
```

**代码实现：**
```cpp
// EventLoop.h
std::atomic<bool> lock_{false};  // 自旋锁
std::vector<std::function<void()>> pendingFunctors_;

// queueInLoop - 投递任务
void EventLoop::queueInLoop(std::function<void()> cb) {
    // 自旋锁
    while (lock_.exchange(true, std::memory_order_acquire)) {
        std::this_thread::yield();  // 让出 CPU
    }
    
    pendingFunctors_.push_back(std::move(cb));
    
    lock_.store(false, std::memory_order_release);
    
    // 唤醒 IO 线程
    if (!isInLoopThread()) {
        wakeup();
    }
}

// doPendingFunctors - 批量执行
void EventLoop::doPendingFunctors() {
    std::vector<std::function<void()>> functors;
    
    // 获取锁
    while (lock_.exchange(true, std::memory_order_acquire)) {
        std::this_thread::yield();
    }
    
    functors.swap(pendingFunctors_);  // O(1) 交换
    lock_.store(false, std::memory_order_release);
    
    // 执行任务（不持有锁）
    for (const auto& functor : functors) {
        functor();
    }
}
```

**面试回答：**
> "我的任务投递机制经历了 3 个版本的演进：
> 
> **第一版：mutex + condition_variable**  
> 问题：mutex 涉及用户态到内核态的切换，开销大。
> 
> **第二版：CAS 无锁队列**  
> 问题：
> - ABA 问题：需要引入版本号（stamp）
> - 内存开销：每个节点需要额外 8 字节存储版本号
> - 复杂性高：需要 Hazard Pointer 或 Epoch 机制解决内存回收
> 
> **第三版：自旋锁 + 批量交换（最终方案）**  
> 为什么选择自旋锁：
> 1. **临界区小**：只有 push_back 一行代码
> 2. **避免上下文切换**：mutex 会导致线程挂起和唤醒
> 3. **批量优化**：IO 线程一次获取所有任务，减少锁竞争
> 
> **关键优化：**
> - 使用 `std::this_thread::yield()` 让出 CPU，避免空转
> - 使用 `swap` 操作批量交换，O(1) 时间复杂度
> - 只在必要时调用 wakeup()，减少系统调用"

---

### 3.6 如何设计变长解码器？解决粘包拆包问题？

**粘包原因：**
- TCP 是流协议，没有消息边界
- 发送方发送 2 次 `write("hello")`
- 接收方可能一次 `read("hellohello")`

**解决方案：**
```cpp
void TcpConnection::handleRead() {
    char buf[65536];
    ssize_t n = read(sockfd_, buf, sizeof(buf));
    
    // 1. 数据存入 Buffer
    inputBuffer_.append(buf, n);
    
    // 2. 循环解码（处理粘包）
    while (true) {
        // 优先查找 \r\n
        const char* crlf = inputBuffer_.findCRLF();
        if (crlf) {
            size_t len = crlf - inputBuffer_.peek();
            std::string msg(inputBuffer_.peek(), len);
            inputBuffer_.retrieve(len + 2);  // 移除已处理数据
            messageCallback_(shared_from_this(), &tempBuffer);
            continue;  // 继续处理下一个包
        }
        
        // 查找 | 分隔符
        const char* pipe = std::find(..., '|');
        if (pipe) {
            size_t len = pipe - inputBuffer_.peek();
            std::string msg(inputBuffer_.peek(), len);
            inputBuffer_.retrieve(len + 1);
            messageCallback_(shared_from_this(), &tempBuffer);
            continue;
        }
        
        // 没有完整消息，退出
        break;
    }
}
```

**Buffer 设计：**
```cpp
class Buffer {
    std::vector<char> buffer_;
    size_t readerIndex_;  // 读指针
    size_t writerIndex_;  // 写指针
    
    // 零拷贝：移动指针而不是移动数据
    void retrieve(size_t len) {
        readerIndex_ += len;
    }
    
    // 查找分隔符
    const char* findCRLF() const {
        return std::search(peek(), begin() + writerIndex_, "\r\n", "\r\n" + 2);
    }
};
```

**面试回答：**
> "我实现了基于分隔符的变长解码器，解决 TCP 粘包问题：
> 
> **粘包原因：**  
> TCP 是流协议，没有消息边界。发送方发送多次 write，接收方可能一次 read 收到多个包。
> 
> **解决方案：**
> 1. 使用 Buffer 累积数据
> 2. 查找分隔符（\r\n 或 |）
> 3. 提取完整消息，调用回调
> 4. 循环处理，直到没有完整消息
> 
> **Buffer 设计亮点：**
> - 双索引设计（readerIndex、writerIndex）
> - 零拷贝：读取数据时只移动指针，不移动内存
> - 自动扩容：空间不足时自动扩容或移动数据到头部"

---

### 3.7 在什么地方使用了智能指针？

**智能指针使用场景：**

| 场景 | 智能指针类型 | 原因 |
|------|------------|------|
| **Channel 管理** | `unique_ptr<Channel>` | Channel 只属于一个 EventLoop |
| **Epoll 管理** | `unique_ptr<Epoll>` | Epoll 只属于一个 EventLoop |
| **TcpConnection** | `shared_ptr<TcpConnection>` | 多个地方共享连接对象 |
| **回调中的连接** | `shared_from_this()` | 保证回调执行时对象不析构 |

**代码示例：**
```cpp
// unique_ptr - 独占所有权
std::unique_ptr<Epoll> epoll_;
std::unique_ptr<Channel> wakeupChannel_;

// shared_ptr - 共享所有权
class TcpConnection : public enable_shared_from_this<TcpConnection> {
    void handleRead() {
        // shared_from_this() 增加引用计数
        messageCallback_(shared_from_this(), &inputBuffer_);
    }
};

// 外部使用
std::shared_ptr<TcpConnection> conn = 
    std::make_shared<TcpConnection>(loop, sockfd);
```

**面试回答：**
> "我使用了两种智能指针：
> 
> **unique_ptr：**  
> - 管理 Channel、Epoll 等独占资源
> - 析构时自动释放，避免内存泄漏
> 
> **shared_ptr：**  
> - 管理 TcpConnection，因为多个地方共享（EventLoop、Channel、回调函数）
> - 使用 enable_shared_from_this，在回调中调用 shared_from_this()
> 
> **关键点：**  
> shared_from_this() 要求对象已经被 shared_ptr 管理，否则会崩溃。  
> 所以我在 TcpConnection 创建后立即用 shared_ptr 接管：
> ```cpp
> auto conn = std::make_shared<TcpConnection>(loop, sockfd);
> ```"

---

### 3.8 使用了哪些设计模式？

| 设计模式 | 应用场景 | 代码位置 |
|---------|---------|---------|
| **Reactor** | 事件驱动架构核心 | EventLoop + Channel + Epoll |
| **观察者** | Channel 监听事件 | `channel->setReadCallback()` |
| **策略** | 回调函数可配置 | `setMessageCallback()` |
| **RAII** | 资源自动管理 | `unique_ptr<Channel>` |
| **工厂** | 创建 TcpConnection | `TcpServer::newConnection()` |

**代码示例：**

**1. Reactor 模式**
```cpp
void EventLoop::loop() {
    while (!quit_) {
        // 1. 等待事件（epoll_wait）
        auto channels = epoll_->poll(10000);
        
        // 2. 分发事件（调用回调）
        for (Channel* channel : channels) {
            channel->handleEvent();  // 回调用户代码
        }
        
        // 3. 执行任务队列
        doPendingFunctors();
    }
}
```

**2. 观察者模式**
```cpp
class Channel {
    std::function<void()> readCallback_;  // 观察者 1
    std::function<void()> writeCallback_; // 观察者 2
    
    void handleEvent() {
        if (readCallback_) readCallback_();  // 通知观察者
    }
};
```

**3. 策略模式**
```cpp
// 用户可以自定义处理策略
server.setMessageCallback([](const TcpConnectionPtr& conn, Buffer* buf) {
    std::string msg = buf->retrieveAllAsString();
    conn->send("Echo: " + msg);
});
```

---

### 3.9 调试时遇到了哪些困难？

**困难 1：eventfd 未读取导致无法再次唤醒**
> **问题**：第二次调用 wakeup() 无效  
> **原因**：第一次的 event 没有被读取，边沿触发不会再次触发  
> **解决**：在 handleRead() 中必须读取 8 字节
> ```cpp
> void handleRead() {
>     uint64_t one = 0;
>     read(wakeupFd_, &one, sizeof(one));  // 必须读完
> }
> ```

**困难 2：shared_from_this 崩溃**
> **问题**：回调中调用 shared_from_this() 崩溃  
> **原因**：对象还未被 shared_ptr 管理时就调用  
> **解决**：确保连接先被 shared_ptr 接管，再注册回调

**困难 3：Buffer 扩容导致指针失效**
> **问题**：peek() 返回的指针在扩容后失效  
> **原因**：vector 扩容后内存地址改变  
> **解决**：每次使用 peek() 都要重新获取指针

---

## 💡 四、最有意思的设计亮点

### 亮点 1：eventfd 跨线程唤醒机制
> "IO 线程在 epoll_wait 阻塞时，其他线程如何唤醒它？  
> 我的方案：
> 1. 创建 eventfd 并注册到 epoll
> 2. 其他线程调用 wakeup() 写入 8 字节
> 3. epoll 返回，触发 read 回调
> 4. 读取 8 字节清除事件  
> 
> 这个设计比 pipe 高效：少一个 fd，没有数据拷贝，边沿触发避免虚假唤醒。"

### 亮点 2：shared_from_this 管理连接生命周期
> "TcpConnection 继承 enable_shared_from_this，解决回调中的对象生命周期问题：
> ```cpp
> void handleRead() {
>     // 回调中调用 shared_from_this()
>     messageCallback_(shared_from_this(), &inputBuffer_);
> }
> ```
> 即使外部删除了连接，只要回调还在执行，引用计数就不为 0，避免悬空指针。"

### 亮点 3：零拷贝的 Buffer 设计
> "Buffer 使用 vector<char> + 双索引设计：
> ```cpp
> std::vector<char> buffer_;
> size_t readerIndex_;  // 读位置
> size_t writerIndex_;  // 写位置
> ```
> 读取数据时不移动内存，只移动 readerIndex，实现零拷贝。  
> 当空间不足时，才一次性移动数据到头部。"

---

## 🎯 五、后端开发面试高频业务题

### 5.1 TCP/IP 网络编程

#### Q1: TCP 三次握手和四次挥手？
**回答：**
```
三次握手：
1. Client → Server: SYN=1, seq=x
2. Server → Client: SYN=1, ACK=1, seq=y, ack=x+1
3. Client → Server: ACK=1, seq=x+1, ack=y+1

目的：确认双方收发能力正常，协商初始序列号

四次挥手：
1. Client → Server: FIN=1, seq=u
2. Server → Client: ACK=1, seq=v, ack=u+1
3. Server → Client: FIN=1, seq=w, ack=u+1
4. Client → Server: ACK=1, seq=u+1, ack=w+1

为什么是四次？
- TCP 是全双工的，关闭需要分别关闭发送和接收方向
- Server 收到 FIN 后可能还有数据要发送，所以先 ACK，等数据发完再 FIN

TIME_WAIT 状态的作用：
1. 确保 Server 收到最后的 ACK
2. 防止旧连接的报文干扰新连接（2MSL 等待时间）
```

#### Q2: TCP 如何保证可靠传输？
**回答：**
```
1. 校验和：检测数据是否损坏
2. 序列号：保证数据有序，解决乱序问题
3. 确认应答（ACK）：接收方确认收到数据
4. 超时重传：发送方超时未收到 ACK 则重传
5. 流量控制：滑动窗口机制，防止接收方缓冲区溢出
6. 拥塞控制：慢启动、拥塞避免、快重传、快恢复
```

#### Q3: TCP 粘包/拆包如何解决？
**回答：**
```
粘包原因：
- TCP 是流协议，没有消息边界
- 发送方多次 write，接收方可能一次 read 收到多个包

解决方案：
1. 固定长度：每个消息固定 N 字节（简单但浪费）
2. 分隔符：使用 \r\n 或特殊字符分隔（HTTP 使用）
3. 长度字段：消息头包含消息长度（最常用）
   - 前 4 字节表示长度
   - 读取时先读长度，再读数据
   
我的项目使用分隔符方案：
- 优先查找 \r\n
- 支持 | 作为备选分隔符
- 循环处理，直到没有完整消息

#### Q5: 进程、线程、协程的区别？
**回答：**
```
进程：
- 资源分配的最小单位
- 有独立的地址空间
- 切换开销大（需要切换页表、TLB 等）
- 通信方式：管道、消息队列、共享内存、信号量

线程：
- CPU 调度的最小单位
- 共享进程地址空间
- 切换开销小（只需保存寄存器）
- 通信方式：互斥锁、条件变量、信号量

协程：
- 用户态的轻量级线程
- 由程序员控制切换（非抢占式）
- 切换开销极小（只需保存栈）
- 适合 IO 密集型任务


---



## 🎯 六、面试总结（1 分钟版本）

> "通过这个网络库项目，我深入理解了高性能网络编程的核心技术：
> 
> **架构层面**：
> - 主从 Reactor 模式：主线程 accept，IO 线程池处理读写
> - 三层线程模型：MainReactor + SubReactor + Worker 线程池
> - 一个线程一个 EventLoop 循环：避免锁竞争，充分利用多核
> 
> **技术亮点**：
> - eventfd 跨线程唤醒：高效、无虚假唤醒
> - 自旋锁 + 批量交换：简单、高效、无 ABA 问题
> - 变长解码器：解决 TCP 粘包拆包
> - shared_ptr + RAII：资源自动管理
> 
> **性能表现**：
> - 4 核 8G 环境：1 万 + 连接，QPS 3-4 万，延迟 < 1ms
> 
> **面试准备**：
> - 深入理解 epoll、TCP、多线程等基础知识
> - 掌握 MySQL、Redis 等中间件原理
> - 了解高并发系统设计方法论
> 
> 这个项目让我从理论到实践，全面掌握了后端开发的核心技术。"


