/* Fictional profiles used exclusively by the product demo. */
(() => {
  const directions = [
    {id: 'product', label: '产品 / 设计', icon: 'layers', color: 'blue', topics: ['需求评审', '用户研究', '原型设计', '项目上线']},
    {id: 'engineering', label: '开发 / 工程', icon: 'code-2', color: 'green', topics: ['前端开发', '代码评审', '项目上线', '技术选型']},
    {id: 'growth', label: '增长 / 数据', icon: 'chart-no-axes-combined', color: 'coral', topics: ['数据分析', 'SQL', 'A/B 测试', '增长实验']},
  ];
  const scenarios = {
    product: {direction: 'product', question: '第一次做产品需求评审，实习生应该准备什么？想听听从用户访谈到需求上线的真实过程。', experience: '做过一个校园二手交易产品的课程项目，负责用户访谈和原型设计。', topics: ['需求评审', '用户研究'], city: '上海'},
    engineering: {direction: 'engineering', question: '第一次参与前端项目，怎么从接需求走到上线？代码评审时最容易忽略哪些问题？', experience: '用 JavaScript 做过一个个人作品网站，希望了解团队里的开发流程。', topics: ['前端开发', '代码评审'], city: '杭州'},
    growth: {direction: 'growth', question: '会写 SQL，也做过留存分析，怎样把一个数据发现变成增长实验？A/B 测试的指标怎么选？', experience: '在课程项目中用 SQL 分析过用户行为，做了一份留存分析报告。', topics: ['数据分析', '增长实验'], city: '北京'},
  };
  const people = [
    {id: 'lin', name: '林小满', initial: '满', direction: 'product', role: '产品实习生', field: '内容社区', city: '上海', color: 'blue', bio: '把模糊的需求，变成能交付的小功能。', topics: ['需求评审', '用户研究', '原型设计'], project: '参与内容社区的创作者工具迭代，从 6 场用户访谈整理需求，完成原型、评审与验收。', detail: '可以一起拆解评审前的材料准备、需求优先级，以及实习生如何把用户反馈带到讨论里。', opening: '你第一次参加需求评审时，准备了哪些材料？哪些问题是现场才发现的？'},
    {id: 'chen', name: '陈予安', initial: '安', direction: 'product', role: '交互设计实习生', field: '协作工具', city: '杭州', color: 'green', bio: '喜欢追问：这个按钮，真的需要吗？', topics: ['原型设计', '用户研究', '项目上线'], project: '为团队协作工具设计任务创建流程，通过可用性测试调整表单与状态反馈，和工程师一起验收上线。', detail: '愿意聊用户测试怎么做、原型交接有哪些细节，以及设计稿和实际产品的差距。', opening: '你在用户测试里发现过哪些意料之外的问题？最后怎样改进设计？'},
    {id: 'zhou', name: '周知远', initial: '远', direction: 'product', role: '产品实习生', field: '企业 SaaS', city: '北京', color: 'coral', bio: '从第一版 PRD，到第一次真实上线。', topics: ['需求评审', '项目上线', '原型设计'], project: '参与企业报表功能从需求调研到首次上线，拆分需求、编写 PRD，并协助验证权限和异常场景。', detail: '可以聊 B 端需求怎么拆、怎么和研发确认边界，以及上线前最值得检查的场景。', opening: '第一次写 PRD 时，哪些细节最容易漏掉？你后来如何改进？'},
    {id: 'xu', name: '许一帆', initial: '帆', direction: 'engineering', role: '前端开发实习生', field: '协作工具', city: '杭州', color: 'green', bio: '认真对待每一个 loading 和空状态。', topics: ['前端开发', '代码评审', '项目上线'], project: '参与团队工作台的表单与列表开发，补齐加载、错误和空状态，通过代码评审后灰度上线。', detail: '愿意聊第一次提 PR 的经历、组件拆分，以及如何验证手机端和异常请求。', opening: '你第一次提交 PR 时被提了哪些意见？上线前怎么验证异常状态？'},
    {id: 'tang', name: '唐嘉宁', initial: '宁', direction: 'engineering', role: '全栈开发实习生', field: '开发者工具', city: '上海', color: 'blue', bio: '让一个小工具，从本地走到真实用户。', topics: ['技术选型', '项目上线', '代码评审'], project: '为内部团队开发任务管理工具，接通前后端接口，并参与日志排查、部署和版本回滚演练。', detail: '可以聊接口怎么约定、技术选型如何做取舍，以及部署之后怎么定位问题。', opening: '你的第一个工具是怎样部署上线的？遇到问题时如何定位？'},
    {id: 'liang', name: '梁可', initial: '可', direction: 'engineering', role: '前端开发实习生', field: '电商交易', city: '北京', color: 'coral', bio: '做一个快一点、稳一点的页面。', topics: ['前端开发', '技术选型', '代码评审'], project: '参与电商活动页开发，优化图片加载与组件渲染，配合测试修复不同设备上的布局问题。', detail: '愿意聊页面性能、CSS 布局、埋点联调和实习生如何读懂已有代码。', opening: '你怎样判断一个页面的性能问题？实习时做过哪些实际优化？'},
    {id: 'song', name: '宋芷', initial: '芷', direction: 'growth', role: '数据分析实习生', field: '内容社区', city: '北京', color: 'coral', bio: '数据背后，是一个个具体的人。', topics: ['数据分析', 'SQL', '增长实验'], project: '分析新用户的首次使用路径，用 SQL 拆分留存与转化，和产品团队一起设计新手引导实验。', detail: '可以聊分析框架、指标口径、怎么从数据里提出一个能验证的假设。', opening: '你如何从留存数据发现问题，再把它变成一个能验证的实验？'},
    {id: 'he', name: '何向南', initial: '南', direction: 'growth', role: '增长运营实习生', field: '教育产品', city: '上海', color: 'green', bio: '一个小实验，也要有清晰的假设。', topics: ['增长实验', 'A/B 测试', '数据分析'], project: '参与学习产品的转化实验，设计分组、确认核心指标，复盘实验结果并记录后续行动。', detail: '愿意聊实验假设怎么写、什么时候该停止实验，以及没有明显提升时如何复盘。', opening: '你第一次做 A/B 测试时怎么选指标？结果不明显时怎样继续？'},
    {id: 'lu', name: '陆星', initial: '星', direction: 'growth', role: '商业分析实习生', field: '电商交易', city: '杭州', color: 'blue', bio: '把分析报告，写成下一步行动。', topics: ['SQL', '数据分析', 'A/B 测试'], project: '分析电商活动的用户漏斗，建立 SQL 查询与可视化报表，帮助运营团队比较活动方案。', detail: '可以聊漏斗分析、SQL 的常见错误和业务同学怎样理解数据结论。', opening: '你怎样向业务同学解释一份分析结论，让它真正推动下一步？'},
  ];
  const tagMap = {'需求评审': '需求调研', '用户研究': '用户研究', '原型设计': '原型设计', '项目上线': '首次上线', '前端开发': '前端开发', '代码评审': '工程实现', '技术选型': '工程实现', '数据分析': '数据分析', 'SQL': 'SQL', 'A/B 测试': 'A/B 测试', '增长实验': '增长实验'};
  function match(demand) {
    return people.filter(person => person.direction === demand.direction).map(person => {
      const overlap = person.topics.filter(topic => demand.topics.includes(topic));
      const sameCity = Boolean(demand.city.trim() && demand.city.trim() === person.city);
      const score = overlap.length * 3 + Number(sameCity);
      const reason = overlap.length ? '你想聊的「' + overlap.join('、') + '」，正是 TA 亲手参与过的环节。' : 'TA 做过' + person.field + '的相关项目，可以从不同角度聊聊你的问题。';
      return {...person, overlap, sameCity, score, reason};
    }).sort((a, b) => b.score - a.score || a.id.localeCompare(b.id));
  }
  window.PingoDemoData = {directions, scenarios, people, match, tagMap};
})();
