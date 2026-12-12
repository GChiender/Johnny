# 接口检查范围

- [REP 103](https://github.com/ros-infrastructure/rep/blob/master/rep-0103.rst) 给出常用单位与坐标约定。常规机体为 x 向前、y 向左、z 向上，光学坐标常用 z 向前、x 向右、y 向下。检查项目明示的例外。
- [REP 105](https://github.com/ros-infrastructure/rep/blob/master/rep-0105.rst) 描述移动平台常见参考系。map、odom、base_link 的职责不同。工具只判断声明的父子关系，不校验旋转、平移、外参与时间插值。
- [ROS 2 服务质量设计](https://design.ros2.org/articles/qos.html) 按提供与请求的方向检查。订阅要求 reliable 时，只有 best_effort 的发布端不能满足。订阅要求 transient_local 时，volatile 发布端不能满足。其余 QoS、发现与具体中间件要另查。
- [Actions](https://design.ros2.org/articles/actions.html) 与[受管节点](https://design.ros2.org/articles/node_lifecycle.html)可用于检查取消、结束状态及生命周期约定。

样例故意包含可靠性差异。应先确认业务能否接受缺失或过期数据，再讨论改哪一端。不要机械地把全部消息设成相同 QoS。
