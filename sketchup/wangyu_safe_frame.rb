# encoding: UTF-8
# frozen_string_literal: true
require 'sketchup.rb'
require 'extensions.rb'

module WangyuRender
  module Frame
    unless file_loaded?(__FILE__)
      extension = SketchupExtension.new('Wangyu 画幅助手', 'wangyu_safe_frame/controller')
      extension.creator = 'Wangyu'
      extension.version = '2.1.0'
      extension.description = '画幅工具栏与菜单，支持锁定构图、构图辅助线、场景安全框记忆与框内导出。'
      Sketchup.register_extension(extension, true)
      file_loaded(__FILE__)
    end
  end
end
