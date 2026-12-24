# encoding: UTF-8
# frozen_string_literal: true
require 'sketchup.rb'
require 'extensions.rb'

module WangyuRender
  module Frame
    unless file_loaded?(__FILE__)
      extension = SketchupExtension.new('Wangyu 画幅助手', 'wangyu_safe_frame/controller')
      extension.creator = 'Wangyu'
      extension.version = '1.1.0'
      extension.description = '两点透视默认锁定构图，使用视口遮罩预览画幅。'
      Sketchup.register_extension(extension, true)
      file_loaded(__FILE__)
    end
  end
end
