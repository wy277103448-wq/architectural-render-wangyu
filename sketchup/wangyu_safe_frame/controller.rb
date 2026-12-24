# encoding: UTF-8
# frozen_string_literal: true
require 'sketchup.rb'

module WangyuRender
  module Frame
    extend self

    FORMATS = %w[4:3 16:9 21:9 3:2 1:1 3:4 2:3 9:16].freeze
    CAMERA_FLAG = defined?(PAGE_USE_CAMERA) ? PAGE_USE_CAMERA : 1
    EPS = 1.0e-9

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

    # Crop within the current camera frame. vpwidth and draw2d use matching
    # units both before and after SketchUp 2025. Do not round the center.
    def bounds(width, height, native, requested)
      w, h = width.to_f, height.to_f
      return nil unless w > 0 && h > 0 && requested > 0
      fw, fh = w, h
      [native, requested].each do |r|
        next unless r && r > 0.0
        if fw > fh * r
          fw = fh * r
        else
          fh = fw / r
        end
      end
      [(w-fw)*0.5, (h-fh)*0.5, (w+fw)*0.5, (h+fh)*0.5]
    end

    if defined?(Sketchup::Overlay)
      class FrameMask < Sketchup::Overlay
        ID = 'wangyu.safe_frame.composition'
        attr_accessor :ratio, :guides

        def initialize
          super(ID, 'Wangyu 画幅遮罩', description: '只遮挡框外区域，不改相机或两点透视。')
          @ratio = 0.0
          @guides = 0
          @shade = Sketchup::Color.new(15, 19, 25, 186)
          @edge = Sketchup::Color.new(255, 255, 255, 215)
        end

        def quad(l, t, r, b)
          [[l,t,0], [r,t,0], [r,b,0], [l,b,0]]
        end

        def draw(view)
          return unless @ratio > 0.0 || @guides.positive?
          w, h = view.vpwidth.to_f, view.vpheight.to_f
          native = view.camera.aspect_ratio
          ratio = @ratio.positive? ? @ratio : (native.positive? ? native : w / h)
          box = Frame.bounds(w, h, native, ratio)
          return unless box
          l, t, r, b = box
          if @ratio.positive?
            view.drawing_color = @shade
            # Four non-overlapping bands avoid dark double-alpha corners.
            [[0,0,w,t], [0,b,w,h], [0,t,l,b], [r,t,w,b]].each do |rect|
              next if rect[2] <= rect[0] || rect[3] <= rect[1]
              view.draw2d(GL_QUADS, quad(*rect))
            end
            view.line_width = 1
            view.line_stipple = ''
            view.drawing_color = @edge
            view.draw2d(GL_LINE_LOOP, quad(l,t,r,b))
          end
          return if @guides.zero?
          view.line_width = 1
          view.line_stipple = ''
          view.drawing_color = @edge
          fractions = (@guides & 1).positive? ? [1.0 / 3, 2.0 / 3] : []
          fractions << 0.5 if (@guides & 2).positive?
          fractions.each do |f|
            x, y = l + (r-l)*f, t + (b-t)*f
            view.draw2d(GL_LINES, [[x,t,0], [x,b,0], [l,y,0], [r,y,0]])
          end
        end
      end
    end

    # One session per model. No preference, geometry or scene writes for preview.
    class Session
      attr_accessor :last_mask, :last_native, :layer, :guides
      attr_reader :modes
      def initialize
        @guides = 0
        @modes = { two_point: true, ordinary: false }
      end

      def ratio
        @layer && @layer.valid? && @layer.enabled? ? @layer.ratio : 0.0
      end
    end

    def session(model)
      @sessions ||= {}
      @sessions.delete_if { |m, _| m.respond_to?(:valid?) && !m.valid? }
      @sessions[model] ||= Session.new
    end

    def kind(model)
      model.active_view.camera.is_2d? ? :two_point : :ordinary
    end

    def locked?(model = Sketchup.active_model)
      return false unless model
      s = session(model)
      s.ratio > 0.0 || s.modes[kind(model)]
    end

    def show_mask(model, value, guides = nil)
      s = session(model)
      old = s.ratio
      guides ||= s.guides
      if value > 0 || guides.positive?
        unless defined?(FrameMask) && model.respond_to?(:overlays)
          raise '锁定构图需要 SketchUp 2023 或更新版本。'
        end
        unless s.layer && s.layer.valid?
          layer = FrameMask.new
          raise '无法注册画幅遮罩。' unless model.overlays.add(layer)
          s.layer = layer
        end
        s.layer.guides = guides
        s.layer.ratio = value
        s.layer.enabled = true unless s.layer.enabled?
        raise '遮罩没有启用。' unless s.layer.enabled?
      elsif s.layer && s.layer.valid?
        s.layer.ratio = 0.0
        s.layer.enabled = false if s.layer.enabled?
      end
      s.guides = guides
      s.last_mask = old if (old-value).abs >= EPS
      model.active_view.invalidate
      label = FORMATS.find { |f| (aspect(f)-value).abs < EPS } || format('%.4g', value)
      Sketchup.status_text = value > 0 ? "已锁定构图 · #{label} 仅预览，原相机画幅不变" : '已清除遮罩，原相机画幅不变'
    rescue StandardError => e
      UI.messagebox("未能切换遮罩，相机未改动。#{e.message}")
    end

    def toggle_lock
      model = Sketchup.active_model
      return unless model
      s = session(model)
      mode = kind(model)
      enable = !locked?(model)
      if !enable && mode == :two_point
        question = "关闭后，再改相机画幅会退出两点透视，并可能丢失平移和缩放。\n仍要关闭锁定构图吗？"
        return unless UI.messagebox(question, MB_YESNO) == IDYES
      end
      show_mask(model, 0.0) if s.ratio > 0
      s.last_mask = s.last_native = nil
      s.modes[mode] = enable
      Sketchup.status_text = enable ? '已锁定构图，选择比例可预览遮罩。' : '已关闭锁定，下次选择比例将更改相机画幅。'
    end

    def preview(value)
      model = Sketchup.active_model
      return unless model
      return show_mask(model, value) if locked?(model)
      view = model.active_view
      old = view.camera.aspect_ratio
      return if (old - value).abs < EPS
      success = change(model, '调整预览画幅') do
        view.camera.aspect_ratio = value
        view.invalidate
      end
      session(model).last_native = old if success
    end

    def previous
      model = Sketchup.active_model
      return unless model
      s = session(model)
      old = locked?(model) ? s.last_mask : s.last_native
      return UI.messagebox('当前模式还没有可恢复的上一画幅。') if old.nil?
      preview(old)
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
      text = '将记录相机、原生画幅、安全框与辅助线。'
      question = "仅覆盖场景「#{page.name}」的相机和画幅？\n#{text}不会自动保存文件。"
      return unless UI.messagebox(question, MB_YESNO) == IDYES
      return unless model == Sketchup.active_model && page == model.pages.selected_page
      ok = change(model, '仅更新场景相机') do
        page.use_camera = true
        raise '场景拒绝相机更新' if page.update(CAMERA_FLAG) == false
        store_frame(model, page)
      end
      Sketchup.status_text = '已更新场景相机。请自行决定是否保存文件。' if ok
    end

    def selected?(label)
      model = Sketchup.active_model
      return false unless model
      active = locked?(model) ? session(model).ratio : model.active_view.camera.aspect_ratio
      (active - aspect(label)).abs < EPS
    end

    require_relative 'features'
    unless file_loaded?(__FILE__)
      menu = UI.menu('Extensions').add_submenu('Wangyu 画幅助手')
      toggle = menu.add_item('锁定构图（遮罩预览）') { toggle_lock }
      menu.set_validation_proc(toggle) { locked? ? MF_CHECKED : MF_UNCHECKED }
      menu.add_separator
      FORMATS.each do |label|
        option = menu.add_item(label) { preview(aspect(label)) }
        menu.set_validation_proc(option) { selected?(label) ? MF_CHECKED : MF_UNCHECKED }
      end
      menu.add_item('自定义画幅…') { custom }
      menu.add_separator
      menu.add_item('撤销上次画幅调整') { previous }
      menu.add_item('清除遮罩 / 恢复自由视口') { preview(0.0) }
      menu.add_separator
      install_features(menu)
      menu.add_item('更新选中场景相机与安全框…') { write_camera }
      begin
        require_relative 'toolbar'
        install_frame_toolbar(menu)
      rescue LoadError, StandardError => e
        warn("[Wangyu] #{e.class}: #{e.message}")
        UI.messagebox("画幅助手工具栏加载失败，仍可使用扩展程序菜单。\n#{e.message}")
      end
      file_loaded(__FILE__)
    end
  end
end
