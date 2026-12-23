# encoding: UTF-8
# frozen_string_literal: true
require 'sketchup.rb'

module WangyuRender
  module Frame
    extend self

    FORMATS = %w[4:3 16:9 21:9 3:2 1:1 3:4 2:3 9:16].freeze
    # Only the camera flag is permitted. Never fall back to a full scene update.
    CAMERA_FLAG = defined?(PAGE_USE_CAMERA) ? PAGE_USE_CAMERA : 1

    def aspect(text)
      pieces = text.to_s.strip.split(/\s*[:：∶比\/]\s*/, -1)
      return nil unless (1..2).cover?(pieces.size)
      numbers = pieces.map { |part| Float(part) }
      return nil unless numbers.all? { |n| n.finite? && n.positive? }
      ratio = numbers.first / numbers.fetch(1, 1.0)
      ratio if (0.05..20.0).cover?(ratio)
    rescue ArgumentError, TypeError
      nil
    end

    def change(model, label)
      started = model.start_operation(label, true)
      raise '无法开始操作' unless started
      yield
      raise '未能提交操作' unless model.commit_operation
      true
    rescue StandardError => e
      model.abort_operation if started
      UI.messagebox("操作未完成。#{e.message}")
      false
    end

    def preview(value)
      model = Sketchup.active_model
      return unless model
      view = model.active_view
      old = view.camera.aspect_ratio
      return if (old - value).abs < 1e-9
      success = change(model, '调整预览画幅') do
        view.camera.aspect_ratio = value
        view.invalidate
      end
      @last = [model, old] if success
    end

    def previous
      unless @last && @last.first.equal?(Sketchup.active_model)
        UI.messagebox('当前模型还没有可恢复的预览画幅。')
        return
      end
      preview(@last.last)
    end

    def custom
      result = UI.inputbox(['宽与高（可填 5:4 或 1.25）'], ['5:4'], '自定义画幅')
      return unless result
      value = aspect(result.first)
      return preview(value) if value
      UI.messagebox('请输入正数，宽除以高应在 0.05 到 20 之间。')
    end

    def write_camera
      model = Sketchup.active_model
      page = model && model.pages.selected_page
      unless page
        UI.messagebox('请先选中需要保存视角的场景。')
        return
      end
      question = "仅覆盖场景「#{page.name}」的相机和画幅？\n当前视角会替换此前设置。不会自动保存文件。"
      return unless UI.messagebox(question, MB_YESNO) == IDYES
      return unless model == Sketchup.active_model && page == model.pages.selected_page
      ok = change(model, '仅更新场景相机') do
        page.use_camera = true
        raise '场景拒绝相机更新' if page.update(CAMERA_FLAG) == false
      end
      Sketchup.status_text = '已更新场景相机。请自行决定是否保存文件。' if ok
    end

    unless file_loaded?(__FILE__)
      menu = UI.menu('Extensions').add_submenu('Wangyu 画幅助手')
      FORMATS.each do |label|
        menu.add_item(label) { preview(aspect(label)) }
      end
      menu.add_item('自定义画幅…') { custom }
      menu.add_separator
      menu.add_item('撤销上次画幅调整') { previous }
      menu.add_item('恢复自由视口') { preview(0.0) }
      menu.add_separator
      menu.add_item('仅更新选中场景相机…') { write_camera }
      file_loaded(__FILE__)
    end
  end
end
