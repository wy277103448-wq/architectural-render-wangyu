# encoding: UTF-8
# frozen_string_literal: true
require 'sketchup.rb'
require 'extensions.rb'

module WangyuRender
  module Frame
    unless file_loaded?(__FILE__)
      extension = SketchupExtension.new('Wangyu 画幅助手', 'wangyu_safe_frame/controller')
      extension.creator = 'Wangyu'
      extension.version = '1.0.0'
      extension.description = '预览相机画幅，按需将当前视角写入选中场景。'
      Sketchup.register_extension(extension, true)
      file_loaded(__FILE__)
    end
  end
end
