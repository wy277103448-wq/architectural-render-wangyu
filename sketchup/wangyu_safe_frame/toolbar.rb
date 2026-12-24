# encoding: UTF-8
# frozen_string_literal: true

module WangyuRender
  module Frame
    # Keep the commands and the toolbar alive for the lifetime of SketchUp.
    TOOLBAR_TITLE = 'Wangyu 画幅助手'
    ICON_DIR = File.join(__dir__, 'icons')

    def add_frame_button(icon, title, hint, check = nil, &action)
      cmd = UI::Command.new(title, &action)
      path = File.join(ICON_DIR, "#{icon}.svg")
      cmd.small_icon = path
      cmd.large_icon = path
      cmd.tooltip = title
      cmd.status_bar_text = hint
      if check
        cmd.set_validation_proc do
          if Sketchup.active_model
            check.call ? MF_CHECKED : MF_UNCHECKED
          else
            MF_GRAYED
          end
        end
      end
      @frame_commands << cmd
      @frame_toolbar.add_item(cmd)
    end

    def build_frame_toolbar
      return @frame_toolbar if @frame_toolbar
      @frame_commands = []
      @frame_toolbar = UI::Toolbar.new(TOOLBAR_TITLE)
      add_frame_button('lock', '锁定构图（遮罩预览）',
                       '勾选时只预览画幅，关闭后选择比例会更改相机画幅。', proc { locked? }) { toggle_lock }
      @frame_toolbar.add_separator
      FORMATS.each do |label|
        add_frame_button("ratio_#{label.tr(':', '_')}", "画幅 #{label}",
                         "切换至 #{label}。锁定构图时只显示遮罩。", proc { selected?(label) }) do
          preview(aspect(label))
        end
      end
      add_frame_button('custom', '自定义画幅…', '输入宽高比，例如 5:4 或 1.25。') { custom }
      @frame_toolbar.add_separator
      add_frame_button('previous', '撤销上次画幅调整', '切回当前模式的上一画幅。') { previous }
      add_frame_button('clear', '清除遮罩 / 恢复自由视口',
                       '锁定时移除遮罩，未锁定时恢复相机自由画幅。') { preview(0.0) }
      @frame_toolbar.add_separator
      add_frame_button('guides', '切换构图辅助线', '依次切换九宫格、十字、组合与关闭。',
                       proc { session(Sketchup.active_model).guides.positive? }) { cycle_guides }
      add_frame_button('export', '导出安全框图片…', '导出框内 PNG 或 JPG，隐藏构图辅助线。') { export_frame }
      add_frame_button('scene', '更新选中场景相机与安全框…',
                       '将相机、安全框和辅助线写入选中场景，不自动保存文件。') { write_camera }
      @frame_toolbar
    end

    def install_frame_toolbar(menu)
      menu.add_separator
      menu.add_item('显示工具栏') { build_frame_toolbar.show }
      bar = build_frame_toolbar
      case bar.get_last_state
      when TB_VISIBLE
        bar.restore
      when TB_NEVER_SHOWN
        bar.show
      end
    end
  end
end
