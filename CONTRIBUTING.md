# Contributing to AI Desktop Pet

感谢你对 **AI Desktop Pet** 的兴趣！无论你是想接入新的 AI 模型、增加新语言、制作可爱的角色包/动作，还是修复 Bug、改进文档，都非常欢迎提交 Issue 或 Pull Request。

---

## 1. 开发环境搭建

- **系统要求**：Windows 10 / 11，Python 3.10+
- **克隆与安装依赖**：

```powershell
git clone https://github.com/koyedes/ai-desktop-pet.git
cd ai-desktop-pet
pip install -r requirements.txt
```

- **可选：构建离线 Live2D WebGL2 渲染包**（不装也可自动使用 `2.5D 灵动` 模式开发）：

```powershell
git clone --depth 1 https://github.com/Misakago/langcore-live2d-studio.git vendor/langcore-live2d-studio
cd vendor/langcore-live2d-studio
npm install
npm run build
cd ../..
```

- **启动本地调试**：

```powershell
python run.py
```

---

## 2. 运行自动化测试

提交 PR 前，请务必确保全量单元与 Qt UI 测试通过（当前共 **67 项测试**）：

```powershell
python -m unittest discover -s tests -v
```

---

## 3. 最受欢迎的贡献方向

可查看 [ROADMAP.md](ROADMAP.md) 和带 `help wanted` 标签的 Issues，特别欢迎以下贡献：

1. **新增 AI 后端（Provider）**
   - 继承 `src/desktop_pet/ai/base.py` 中的 `AIProvider` 抽象类；
   - 在 `src/desktop_pet/ai/registry.py` 注册新后端，并在配置中心提供对应配置项与单元测试；
   - 切勿在代码中硬编码或向日志打印任何用户 API Key。
2. **新增或完善语言包（i18n）**
   - 所有界面文案与离线互动词库集中在 `src/desktop_pet/i18n.py`、`src/desktop_pet/offline.py` 与 `src/desktop_pet/zones.py`；
   - 切换语言时需保持零重启热刷新。
3. **新增角色包 / 动作 / 互动功能**
   - 角色预设位于 `src/desktop_pet/characters/`；
   - 仅提交你有合法授权或明确可开源分发的原创/CC 协议素材，并在 `README.md` 注明画师署名与来源。
4. **Bug 修复与体验打磨**
   - 请尽量为修复的 Bug 补充至少一条回归测试用例（`tests/test_pet.py` 或 `tests/test_ui.py`）。

---

## 4. 提交规范与隐私底线

- **严禁提交任何个人隐私数据**：包括但不限于 `config/settings.json`、`data/`、`desktop_pet.log`、个人 API Key、私人聊天记录或私人记忆文件（默认已在 `.gitignore` 中排除）。
- **保持架构解耦**：新增能力尽量通过 `ai/`、`memory/`、`renderers/`、`offline.py` 等清晰接口接入，避免破坏便携相对路径与离线模式可用性。
- **Commit 风格**：推荐使用简洁清晰的语义化前缀，如 `feat:`、`fix:`、`docs:`、`test:`、`refactor:`。

再次感谢每一位参与共建的伙伴！🐾✨
