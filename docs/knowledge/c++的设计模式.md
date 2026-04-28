# C++ 设计模式

## 1. 设计模式核心思想

设计模式不是模板，而是解决特定问题的思考方式。每个模式背后都有明确的问题场景和设计权衡。

## 2. 创建型模式

### 2.1 单例模式
**核心问题**：如何确保一个类只有一个实例，且全局可访问？

**设计思路**：
- 私有化构造函数，防止外部直接创建
- 用静态成员变量存储唯一实例
- 提供静态方法作为访问入口

**实现要点**：
- 线程安全：C++11后用静态局部变量（线程安全初始化）
- 内存管理：考虑析构时机，可使用智能指针
- 防止拷贝：禁用拷贝构造和赋值操作符

**示例代码**：
```cpp
class Singleton {
private:
    Singleton() = default; // 私有构造
    Singleton(const Singleton&) = delete; // 禁用拷贝
    Singleton& operator=(const Singleton&) = delete; // 禁用赋值
    
public:
    static Singleton& getInstance() {
        static Singleton instance; // C++11线程安全
        return instance;
    }
};
```

**适用场景**：全局配置、日志系统、连接池

### 2.2 工厂模式
**核心问题**：如何将对象创建与使用分离，避免硬编码具体类型？

**设计思路**：
- 定义产品接口（抽象类）
- 具体产品实现接口
- 工厂负责创建具体产品

**实现要点**：
- 利用多态：通过基类指针指向派生类对象
- 依赖倒置：依赖抽象，不依赖具体实现
- 扩展性：新增产品只需添加具体类和相应工厂

**示例代码**：
```cpp
// 产品接口（抽象类）
class Product {
public:
    virtual void use() = 0;
    virtual ~Product() = default;
};

// 具体产品
class ConcreteProduct : public Product {
public:
    void use() override { /* 实现 */ }
};

// 工厂
class Factory {
public:
    static std::unique_ptr<Product> createProduct() {
        return std::make_unique<ConcreteProduct>();
    }
};
```

**适用场景**：对象创建逻辑复杂、需要根据条件创建不同类型对象

## 3. 结构型模式

### 3.1 适配器模式
**核心问题**：如何让接口不兼容的类一起工作？

**设计思路**：
- 创建适配器类，实现目标接口
- 内部持有被适配对象
- 在适配器方法中调用被适配对象的方法

**实现要点**：
- 组合优于继承：适配器持有被适配对象
- 接口转换：将目标接口转换为被适配对象的接口
- 透明性：客户端只与目标接口交互

**适用场景**：集成legacy代码、第三方库接口不匹配

### 3.2 装饰器模式
**核心问题**：如何动态给对象添加功能，而不修改原类？

**设计思路**：
- 装饰器与被装饰对象实现同一接口
- 装饰器持有被装饰对象
- 在调用被装饰对象方法前后添加额外逻辑

**实现要点**：
- 保持接口一致：装饰器和被装饰对象实现同一接口
- 递归组合：多个装饰器可以嵌套使用
- 动态添加：运行时动态添加功能

**适用场景**：需要动态添加功能、避免子类爆炸

## 4. 行为型模式

### 4.1 观察者模式
**核心问题**：如何实现对象间的一对多依赖，当一个对象状态变化时通知所有依赖者？

**设计思路**：
- 定义观察者接口（抽象类），包含更新方法
- 定义被观察者接口，包含添加/删除/通知观察者方法
- 具体被观察者维护观察者列表，状态变化时通知所有观察者

**实现要点**：
- 接口设计：使用抽象类定义观察者和被观察者接口
- 多态：通过基类指针调用具体观察者的更新方法
- 内存管理：使用智能指针管理观察者对象，避免悬空指针
- 线程安全：多线程环境下需要考虑同步

**示例代码**：
```cpp
// 观察者接口（抽象类）
class Observer {
public:
    virtual void update() = 0;
    virtual ~Observer() = default;
};

// 被观察者接口
class Subject {
public:
    virtual void attach(std::shared_ptr<Observer> observer) = 0;
    virtual void detach(std::shared_ptr<Observer> observer) = 0;
    virtual void notify() = 0;
    virtual ~Subject() = default;
};

// 具体被观察者
class ConcreteSubject : public Subject {
private:
    std::vector<std::weak_ptr<Observer>> observers; // 使用weak_ptr避免循环引用
    int state;
    
public:
    void attach(std::shared_ptr<Observer> observer) override {
        observers.push_back(observer);
    }
    
    void detach(std::shared_ptr<Observer> observer) override {
        // 移除观察者
    }
    
    void notify() override {
        for (auto& weakObs : observers) {
            if (auto obs = weakObs.lock()) {
                obs->update();
            }
        }
    }
    
    void setState(int s) {
        state = s;
        notify(); // 状态变化时通知
    }
};

// 具体观察者
class ConcreteObserver : public Observer {
private:
    std::shared_ptr<ConcreteSubject> subject;
    
public:
    ConcreteObserver(std::shared_ptr<ConcreteSubject> s) : subject(s) {}
    
    void update() override {
        // 响应状态变化
    }
};
```

**适用场景**：事件处理、消息通知、状态监控

### 4.2 策略模式
**核心问题**：如何在运行时选择不同的算法，避免复杂的条件判断？

**设计思路**：
- 定义策略接口（抽象类）
- 具体策略实现接口
- 上下文类持有策略对象，根据需要切换

**实现要点**：
- 算法封装：每个策略封装一个算法
- 运行时切换：通过设置不同的策略对象改变行为
- 消除条件语句：用多态替代if-else或switch

**适用场景**：多种算法选择、算法需要频繁切换

## 5. 设计模式与C++特性结合

### 5.1 智能指针与设计模式
- **单例模式**：使用`std::unique_ptr`管理实例，避免内存泄漏
- **观察者模式**：使用`std::weak_ptr`避免循环引用
- **工厂模式**：返回`std::unique_ptr`，明确所有权

### 5.2 Lambda与设计模式
- **策略模式**：用lambda表达式作为策略，简化代码
- **命令模式**：用lambda封装命令，避免创建大量命令类

### 5.3 模板与设计模式
- **工厂模式**：使用模板工厂，减少重复代码
- **策略模式**：使用模板策略，提高性能

## 6. 面试常见问题

### 6.1 单例模式的线程安全实现
**问题**：如何实现线程安全的单例模式？

**答案**：
- C++11前：使用双重检查锁定（DCLP）
- C++11后：使用静态局部变量（线程安全初始化）
- 推荐：`static Singleton instance;`，简洁且线程安全

### 6.2 观察者模式的内存管理
**问题**：观察者模式如何避免内存泄漏？

**答案**：
- 使用`std::weak_ptr`存储观察者，避免循环引用
- 被观察者持有`weak_ptr<Observer>`，观察者持有`shared_ptr<Subject>`
- 观察者销毁时自动从被观察者列表中移除

### 6.3 装饰器模式与继承的区别
**问题**：装饰器模式相比继承有什么优势？

**答案**：
- **灵活性**：动态添加功能，继承是静态的
- **组合性**：多个装饰器可以组合，继承容易导致类爆炸
- **松耦合**：不修改原类，继承会形成强耦合
- **运行时**：运行时添加功能，继承是编译时确定

### 6.4 工厂模式的应用场景
**问题**：什么时候使用工厂模式？

**答案**：
- 对象创建逻辑复杂，需要集中管理
- 需要根据条件创建不同类型的对象
- 希望将对象创建与使用分离
- 系统需要统一的对象创建接口
