# frozen_string_literal: true
module LocalSketchupMCP
  module CameraControl
    def self.vector(value, name)
      raise "#{name}: three finite numbers required" unless value.is_a?(Array) && value.length == 3 && value.all? { |n| n.is_a?(Numeric) && n.finite? }
      value
    end

    def self.number(value, min, max, name)
      raise "Invalid #{name}" unless value.is_a?(Numeric) && value.finite? && value >= min && value <= max
      value
    end

    def self.info(model)
      cam = model.active_view.camera
      { eye_mm: cam.eye.to_a.map { |n| n * 25.4 }, target_mm: cam.target.to_a.map { |n| n * 25.4 },
        up: cam.up.to_a, perspective: cam.perspective?,
        height_mm: cam.perspective? ? nil : cam.height * 25.4, fov: cam.perspective? ? cam.fov : nil }
    end

    def self.run(model, request)
      view = model.active_view
      case request['action']
      when 'camera_info'
        return info(model)
      when 'set_camera'
        eye = Geom::Point3d.new(vector(request['eye_mm'], 'eye_mm').map { |n| n.mm })
        target = Geom::Point3d.new(vector(request['target_mm'], 'target_mm').map { |n| n.mm })
        up = Geom::Vector3d.new(vector(request['up'], 'up'))
        direction = target - eye
        raise 'Eye and target must differ' if direction.length < 0.000001
        raise 'Up must not be zero or parallel to direction' if up.length < 0.000001 || direction.normalize.cross(up.normalize).length < 0.000001
        projection = request['perspective']
        raise 'perspective must be boolean' unless projection == true || projection == false
        height = number(request['height_mm'], 0.01, 1e9, 'height_mm')
        fov = number(request['fov'], 1, 120, 'fov')
        camera = Sketchup::Camera.new(eye, target, up, projection)
        if projection
          camera.fov = fov
        else
          camera.height = height.mm
        end
        view.camera = camera
      when 'zoom_to'
        ids = request['entity_path']
        raise 'Nonempty instance path required' unless ids.is_a?(Array) && !ids.empty? && ids.length <= 64 && ids.all? { |id| id.is_a?(Integer) && id > 0 }
        entities = model.entities
        transform = Geom::Transformation.new
        bounds = nil
        ids.each do |id|
          item = entities.find { |e| e.persistent_id == id }
          raise 'Invalid group/component instance path' unless item && item.respond_to?(:definition)
          bounds = Geom::BoundingBox.new
          8.times { |i| bounds.add(item.bounds.corner(i).transform(transform)) }
          transform *= item.transformation
          entities = item.definition.entities
        end
        raise 'Empty target bounds' if bounds.empty?
        old = view.camera
        direction = old.direction.normalize
        right = direction.cross(old.up).normalize
        vertical = right.cross(direction).normalize
        center = bounds.center
        offsets = 8.times.map { |i| bounds.corner(i) - center }
        aspect = view.vpwidth.to_f / [view.vpheight, 1].max
        half_y = offsets.map { |v| v.dot(vertical).abs }.max
        half_x = offsets.map { |v| v.dot(right).abs }.max
        height = [half_y * 2, half_x * 2 / aspect, 0.01.mm].max * 1.15
        if old.perspective?
          tan_y = Math.tan(old.fov * Math::PI / 360)
          tan_y /= aspect if old.fov_is_height? == false
          distance = offsets.map { |v| [v.dot(vertical).abs / tan_y, v.dot(right).abs / (tan_y * aspect)].max * 1.15 - v.dot(direction) }.max
          distance = [distance, bounds.diagonal, 1.mm].max
        else
          distance = [old.eye.distance(old.target), bounds.diagonal * 2, 1.mm].max
        end
        offset = direction.clone
        offset.length = distance
        camera = Sketchup::Camera.new(center - offset, center, vertical, old.perspective?)
        if old.perspective?
          camera.fov = old.fov
        else
          camera.height = height
        end
        view.camera = camera
      else
        raise 'Unknown camera action'
      end
      view.invalidate
      info(model)
    end
  end
end
