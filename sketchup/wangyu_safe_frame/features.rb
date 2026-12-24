# encoding: UTF-8
# frozen_string_literal: true
require 'tmpdir'

module WangyuRender
  module Frame
    DICT = 'WangyuSafeFrame'
    GUIDES = %w[关闭 九宫格 十字 组合].freeze

    def set_guides(code)
      model = Sketchup.active_model
      return unless model
      show_mask(model, session(model).ratio, code)
      Sketchup.status_text = "构图辅助线 · #{GUIDES[code]}"
    end

    def cycle_guides
      model = Sketchup.active_model
      set_guides((session(model).guides + 1) % 4) if model
    end

    def store_frame(model, page)
      view = model.active_view
      raise '视口不可用' unless view.vpheight.positive? && view.vpwidth.positive?
      page.set_attribute(DICT, 'aspect', session(model).ratio.to_f)
      page.set_attribute(DICT, 'viewport_aspect', view.vpwidth.to_f / view.vpheight)
      page.set_attribute(DICT, 'guide_mode', session(model).guides)
    end

    def restore_later(model, page = nil)
      return unless model
      UI.start_timer(0, false) do
        next unless model == Sketchup.active_model
        next if model.respond_to?(:valid?) && !model.valid?
        current = model.pages.selected_page
        next if page && page != current
        owner = current || model
        ratio = owner.get_attribute(DICT, 'aspect',
                                    owner.get_attribute('HyLanSafeFrame', 'aspect', 0)).to_f
        ratio = 0.0 unless (0.05..20.0).cover?(ratio)
        guides = owner.get_attribute(DICT, 'guide_mode', 0).to_i
        guides = 0 unless (0..3).cover?(guides)
        s = Frame.session(model)
        Frame.show_mask(model, ratio, guides) if ratio.positive? || guides.positive? || s.layer
        s.last_mask = s.last_native = nil
      rescue StandardError => e
        warn("[Wangyu] 安全框恢复失败 #{e.message}")
      end
    end

    class SceneWatch
      def frameChange(_from, to, done)
        Frame.restore_later(Sketchup.active_model, to) if to && done >= 0.999
      end
    end

    class ModelWatch < Sketchup::AppObserver
      def onOpenModel(model)
        Frame.restore_later(model)
      end

      def onActivateModel(model)
        Frame.restore_later(model)
      end
    end

    # Keep the actual camera intact. Export at viewport scale and copy the
    # central pixels in native byte order, including alpha when present.
    def crop_image(source, dest, w, h)
      im = Sketchup::ImageRep.new
      im.load_file(source)
      raise '视口导出尺寸不足，请调整窗口或降低长边' if im.width < w || im.height < h
      bits = im.bits_per_pixel
      raise '视口图片色深不受支持' unless [24, 32].include?(bits)
      bytes = bits / 8
      stride = im.width * bytes + im.row_padding
      offset = (im.height - h) / 2 * stride + (im.width - w) / 2 * bytes
      data = im.data
      rows = String.new(encoding: Encoding::BINARY, capacity: w * h * bytes)
      h.times { |i| rows << data.byteslice(offset + i * stride, w * bytes) }
      im.set_data(w, h, bits, 0, rows)
      im.save_file(dest)
      raise '写入图片失败' unless File.size?(dest)
    end

    def export_frame
      model = Sketchup.active_model
      return unless model
      view = model.active_view
      s = session(model)
      vw, vh = view.vpwidth.to_f, view.vpheight.to_f
      native = view.camera.aspect_ratio
      target = s.ratio.positive? ? s.ratio : (native.positive? ? native : vw / vh)
      l, t, r, b = bounds(vw, vh, native, target)
      answer = UI.inputbox(['格式', '长边像素', '抗锯齿', '透明背景（PNG）'],
                           ['PNG', 4096, '是', '否'], ['PNG|JPG', '', '是|否', '否|是'], '导出安全框')
      return unless answer
      ext, edge = answer[0].downcase, Integer(answer[1])
      raise '长边应为 256 至 16000 像素' unless (256..16_000).cover?(edge)
      w, h = target >= 1 ? [edge, (edge / target).round] : [(edge * target).round, edge]
      scale = [w / (r-l), h / (b-t)].max
      aw, ah = [(vw*scale).round, w].max, [(vh*scale).round, h].max
      raise '中间图太大，请降低长边或调整视口比例' if [aw, ah].max > 16_000
      name = [model.title, model.pages.selected_page&.name, "#{w}x#{h}"].compact.join('_')
      name = name.gsub(/[\\\/:*?"<>|]/, '_')
      dir = model.path.empty? ? Dir.home : File.dirname(model.path)
      path = UI.savepanel('导出安全框图片', dir, "#{name}.#{ext}")
      return unless path
      path += ".#{ext}" unless path.downcase.end_with?(".#{ext}")
      raise '此文件已存在，请使用新文件名' if File.exist?(path)
      layer = s.layer
      hide = layer && layer.valid? && layer.enabled?
      begin
        layer.enabled = false if hide
        view.refresh
        Dir.mktmpdir('wangyu-frame') do |tmp|
          raw = File.join(tmp, 'viewport.png')
          ok = view.write_image(filename: raw, width: aw, height: ah, antialias: answer[2] == '是',
                                transparent: ext == 'png' && answer[3] == '是')
          raise 'SketchUp 导出视口失败' unless ok
          crop_image(raw, path, w, h)
        end
        Sketchup.status_text = "已导出 #{w}×#{h}  #{path}"
      ensure
        layer.enabled = true if hide && layer.valid?
        view.invalidate
      end
    rescue StandardError => e
      UI.messagebox("导出未完成。#{e.message}")
    end

    def install_features(menu)
      sub = menu.add_submenu('构图辅助线')
      GUIDES.each_with_index do |title, i|
        item = sub.add_item(title) { set_guides(i) }
        sub.set_validation_proc(item) do
          m = Sketchup.active_model
          m && session(m).guides == i ? MF_CHECKED : MF_UNCHECKED
        end
      end
      menu.add_item('导出安全框图片…') { export_frame }
      @model_watch = ModelWatch.new
      Sketchup.add_observer(@model_watch)
      @scene_watch = SceneWatch.new
      @observer_id = Sketchup::Pages.add_frame_change_observer(@scene_watch)
      restore_later(Sketchup.active_model)
    end
  end
end
