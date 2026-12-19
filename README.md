# Skills

- [lecture-review-pdf](lecture-review-pdf/README.md)：有来源页码的课程复习 PDF。
- [email-draft](email-draft/README.md)：Windows / macOS 通用的中英文邮件撰写，三种礼貌风格，缺少语言或风格时先选择。
- [project-change-lifecycle](project-change-lifecycle/SKILL.md) 用于复杂项目修改，涵盖规划、实施、模型分工、复核与交付。

各 skill 的正式生成成果保存在 `output/<skill名称>/`。其中只有 PDF 复习笔记随仓库同步；导出的 skill ZIP 压缩包、其他生成格式和 `.tmp/` 临时文件不会上传。

正式 PDF 统一使用 `<标识>__<范围>__<类型>.pdf`；旧版放在所属区域的 `archive/`，文件名末尾加 `__rNN`，例如 `课程__范围__StudyGuide__r01.pdf`。各字段的具体含义由生成它的 skill 定义，详见对应 README。

课程复习 PDF 的本地 XeLaTeX 工程保存在 `latex/lecture-review-pdf/<课程编码>/<PDF 主文件名>/`，其中的 `.tex` 与 PDF 同名。工程包含复编所需的裁图和独立的 `build/` 编译目录，随 PDF 按同一修订号归档。`latex/` 不随 Git 同步。详见 [LaTeX 工程与归档](lecture-review-pdf/README.md#latex-工程与归档)。
