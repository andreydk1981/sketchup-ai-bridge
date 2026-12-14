# frozen_string_literal: true
# Load manually in SketchUp Ruby Console. Trusted local code, not a sandbox.
require 'json'
require 'fileutils'
require 'securerandom'
require 'tmpdir'
load File.join(__dir__, 'camera.rb')

module LocalSketchupMCP
  ROOT = File.expand_path(__dir__) unless const_defined?(:ROOT)
  QUEUE = File.join(ROOT, 'var', 'queue') unless const_defined?(:QUEUE)

  class Tracker < Sketchup::ModelObserver
    def onTransactionCommit(model); LocalSketchupMCP.transaction(true); end
    def onTransactionUndo(model); LocalSketchupMCP.transaction; end
    def onTransactionRedo(model); LocalSketchupMCP.transaction; end
    def onTransactionAbort(model); LocalSketchupMCP.transaction; end
    def onTransactionStart(model); LocalSketchupMCP.transaction; end
  end

  class AppTracker < Sketchup::AppObserver
    def onNewModel(model); LocalSketchupMCP.invalidate_model; end
    def onOpenModel(model); LocalSketchupMCP.invalidate_model; end
    def onActivateModel(model); LocalSketchupMCP.invalidate_model; end
  end

  class << self
    def invalidate_model
      @model.remove_observer(@observer) if @model && @observer
      @model = nil
      @last_edit = nil
      @heartbeat_at = nil
    end

    def transaction(committed = false)
      @revision = (@revision || 0) + 1
      @commits = (@commits || 0) + 1 if committed
    end

    def atomic(path, data)
      temp = path + ".#{SecureRandom.hex(8)}.tmp"
      File.open(temp, 'wb') { |f| f.write(JSON.generate(data)); f.flush; f.fsync }
      File.rename(temp, path)
    end

    def attach
      model = Sketchup.active_model
      if @model != model
        @model.remove_observer(@observer) if @model && @observer
        @model = model
        @token = SecureRandom.uuid
        @revision = 0
        @last_edit = nil
        @observer = Tracker.new
        model.add_observer(@observer)
      end
      model
    end

    def identity(model)
      { session_id: @session, model_token: @token, path: model.path, title: model.title,
        modified: model.modified?, revision: @revision, entity_count: model.entities.length }
    end

    def entity(e)
      b = e.bounds
      out = { id: e.persistent_id, type: e.typename,
              bounds_mm: b.empty? ? nil : [b.min.to_a.map { |n| n * 25.4 }, b.max.to_a.map { |n| n * 25.4 }] }
      out[:name] = e.name if e.respond_to?(:name)
      if e.respond_to?(:definition)
        out[:definition] = e.definition.name
        out[:definition_id] = e.definition.persistent_id
        out[:child_count] = e.definition.entities.length
        out[:transform_inches] = e.transformation.to_a
      end
      out
    end

    def normalized(path)
      return '' if path.empty?
      value = File.expand_path(path).tr('\\', '/').downcase
      begin
        # macOS can report the same file name composed (NFC) or decomposed (NFD).
        value.unicode_normalize(:nfc)
      rescue StandardError, LoadError
        value
      end
    end

    # Fresh binding for execute_ruby: only `model` is visible; self stays this module as before.
    def script_binding(model)
      binding
    end

    def check_model(q, model)
      raise 'Session changed; inspect model_info again' unless q['session_id'] == @session
      raise 'Model changed; inspect model_info again' unless q['model_token'] == @token
      raise 'Model path mismatch' unless normalized(q.fetch('expected_path')) == normalized(model.path)
    end

    def dispatch(q)
      model = attach
      return identity(model).merge(selection: model.selection.map { |e| entity(e) },
        objects: model.entities.grep(Sketchup::Drawingelement).select { |e| e.respond_to?(:definition) }.first(200).map { |e| entity(e) }) if q['action'] == 'model_info'
      check_model(q, model)
      case q['action']
      when 'open'
        raise 'Unsaved model changes; save explicitly before opening' if model.modified?
        raise 'Exit component edit mode first' if model.active_path
        path = q.fetch('input_path')
        raise 'Existing absolute .skp path required' unless path.match?(/\A(?:[A-Za-z]:[\\\/]|\/)/) && File.extname(path).downcase == '.skp' && File.file?(path)
        @last_edit = nil
        status = Sketchup.open_file(path, with_status: true)
        raise 'Open failed; inspect active model' if status == false
        opened = attach
        raise 'Opened path mismatch; inspect active model' unless normalized(opened.path) == normalized(path)
        identity(opened).merge(load_status: status)
      when 'camera_info', 'set_camera', 'zoom_to'
        { camera: CameraControl.run(model, q), model: identity(model) }
      when 'inspect'
        parent = q['parent_id'] == 0 ? model : model.find_entity_by_persistent_id(q['parent_id'])
        raise 'Parent not found' unless parent
        entities = parent.is_a?(Sketchup::ComponentInstance) ? parent.definition.entities : parent.entities
        { total: entities.length, offset: q['offset'], entities: entities.to_a.slice(q['offset'], q['limit']).to_a.map { |e| entity(e) } }
      when 'ruby'
        raise 'Exit component edit mode first' if model.active_path
        @last_edit = nil
        commits_before = @commits || 0
        job_id = q['job_id']
        model.start_operation(q['operation_name'], true)
        begin
          # User code gets its own binding: its locals can never clobber this dispatcher's state (q, path, ...).
          result = eval(q['code'], script_binding(model), '(MCP Ruby)', 1)
          JSON.generate(result) # Validate before committing.
        rescue Exception => error
          model.abort_operation
          raise error
        end
        # Nothing that can fail runs between validation and commit; after commit no abort is possible.
        model.commit_operation
        @last_edit = { job: job_id, revision: @revision } if (@commits || 0) > commits_before
        { value: result, model: identity(model) }
      when 'undo'
        raise 'Undo refused: not the latest unchanged MCP transaction' unless @last_edit && @last_edit[:job] == q['edit_job_id'] && @last_edit[:revision] == @revision
        Sketchup.undo
        @last_edit = nil
        identity(model)
      when 'save'
        path = q.fetch('output_path')
        raise 'Absolute .skp path required' unless path.match?(/\A(?:[A-Za-z]:[\\\/]|\/)/) && File.extname(path).downcase == '.skp'
        raise 'Target exists; set overwrite explicitly' if File.exist?(path) && !q['overwrite']
        raise 'Parent directory missing' unless Dir.exist?(File.dirname(path))
        raise 'Save failed' unless model.save(path)
        identity(model)
      when 'export'
        dir = File.join(ROOT, 'var', 'exports')
        FileUtils.mkdir_p(dir)
        path = File.join(dir, q['job_id'] + '.png')
        raise 'Export failed' unless model.active_view.write_image(filename: path, width: q['width'], height: q['height'], antialias: true)
        { path: path }
      when 'export_cad'
        raise 'Save the model explicitly before CAD export' if model.modified? || model.path.empty?
        raise 'Exit component edit mode first' if model.active_path
        raise 'CAD export requires SketchUp Pro' unless Sketchup.is_pro?
        path = q.fetch('output_path')
        ext = File.extname(path).downcase
        raise 'Absolute .dwg or .dxf output path required' unless path.match?(/\A(?:[A-Za-z]:[\\\/]|\/)/) && %w[.dwg .dxf].include?(ext)
        raise 'Export into ORIGINAL is forbidden' if path.split(/[\\\/]/).any? { |part| part.casecmp('original').zero? }
        raise 'Output parent directory missing' unless Dir.exist?(File.dirname(path))
        raise 'Target exists; set overwrite explicitly for a file' if File.exist?(path) && (!q['overwrite'] || !File.file?(path))
        version = q.fetch('acad_version', 'acad_2013')
        raise 'Unsupported CAD version' unless %w[acad_12 acad_13 acad_14 acad_2000 acad_2004 acad_2007 acad_2010 acad_2013].include?(version)
        raise 'Invalid job identity' unless q.fetch('job_id').match?(/\A[0-9a-f]{32}\z/)
        options = { acad_version: version, faces_flag: true, edges: q['edges'] == true,
                    materials: q['materials'] == true, construction_geometry: false,
                    dimensions: false, text: false, show_summary: false }
        units_before = model.options['UnitsOptions']['LengthUnit']
        root_count_before = model.entities.length
        bounds_before = model.bounds
        # SketchUp's CAD exporter also writes "Audit report.txt". Isolate all
        # exporter sidecars, so an existing report in the destination is untouched.
        stage_dir = Dir.mktmpdir(".bridge-cad-#{q['job_id']}-", File.dirname(path))
        stage = File.join(stage_dir, File.basename(path))
        begin
          raise 'Native CAD export failed' unless model.export(stage, options)
          raise 'Native exporter did not create a nonempty file' unless File.file?(stage) && File.size(stage) > 6
          if ext == '.dwg'
            signature = File.open(stage, 'rb') { |stream| stream.read(6) }
            raise 'Invalid DWG signature' unless signature.match?(/\AAC\d{4}\z/)
          end
          raise 'Exporter changed source model state; inspect before continuing' if model.modified? || model.entities.length != root_count_before || model.options['UnitsOptions']['LengthUnit'] != units_before
          raise 'Target appeared during export; overwrite not authorized' if File.exist?(path) && !q['overwrite']
          File.rename(stage, path)
          { path: path, bytes: File.size(path), format: ext.delete_prefix('.'),
            options: options, length_unit: units_before,
            source_bounds_mm: bounds_before.empty? ? nil : [bounds_before.min.to_a.map { |n| n * 25.4 }, bounds_before.max.to_a.map { |n| n * 25.4 }],
            model: identity(model) }
        ensure
          safe_parent = File.dirname(File.expand_path(stage_dir)) == File.expand_path(File.dirname(path))
          safe_name = File.basename(stage_dir).start_with?(".bridge-cad-#{q['job_id']}-")
          raise 'Unsafe staging cleanup path; inspect directory' unless safe_parent && safe_name
          FileUtils.remove_entry_secure(stage_dir) if File.directory?(stage_dir)
        end
      else
        raise 'Unknown action'
      end
    end

    def tick
      return if @busy
      @busy = true
      begin
        # macOS keeps running with no model window open; wait quietly until one exists.
        return unless Sketchup.active_model
        model = attach
        if !@heartbeat_at || Time.now.to_f - @heartbeat_at >= 1
          atomic(File.join(QUEUE, 'bridge.json'), identity(model).merge(heartbeat: Time.now.to_f, pid: Process.pid, version: '0.1.0'))
          @heartbeat_at = Time.now.to_f
        end
        path = Dir.glob(File.join(QUEUE, '*.request.json')).min_by { |f| File.mtime(f) }
        return unless path
        id = File.basename(path).split('.').first
        running = File.join(QUEUE, id + '.running.json')
        result_path = File.join(QUEUE, id + '.result.json')
        # A prior claim/result is never replayed, even after reloading the bridge.
        if File.exist?(running) || File.exist?(result_path)
          File.rename(path, path + '.duplicate')
          return
        end
        File.rename(path, running)
        begin
          q = JSON.parse(File.read(running, encoding: 'UTF-8'))
          raise 'Job identity mismatch' unless q['job_id'] == id
          raise 'Expired queued command; not executed' if Time.now.to_f > q.fetch('expires_at')
          raise 'Bridge session changed; not executed' unless q['bridge_session'] == @session
          result = dispatch(q)
          @last_command_finished_at = Time.now.to_f
          atomic(result_path, { job_id: id, state: 'completed', result: result })
        rescue Exception => error
          @last_command_finished_at = Time.now.to_f
          atomic(result_path, { job_id: id, state: 'failed', error: "#{error.class}: #{error.message}", backtrace: error.backtrace&.first(8) })
        end
      rescue StandardError => error
        warn "SketchUp MCP: #{error.class}: #{error.message}"
      ensure
        @busy = false
      end
    end

    def stop
      UI.stop_timer(@timer) if @timer
      @timer = nil
      @model.remove_observer(@observer) if @model && @observer
      @model = nil
      Sketchup.remove_observer(@app_observer) if @app_observer
      @app_observer = nil
      @lock.close if @lock && !@lock.closed?
      @lock = nil
    end

    def start
      stop
      FileUtils.mkdir_p(QUEUE)
      @lock = File.open(File.join(QUEUE, 'bridge.lock'), 'a')
      unless @lock.flock(File::LOCK_EX | File::LOCK_NB)
        @lock.close
        @lock = nil
        raise 'Another SketchUp instance already owns this bridge'
      end
      @session = SecureRandom.uuid
      @busy = false
      @heartbeat_at = nil
      @app_observer = AppTracker.new
      Sketchup.add_observer(@app_observer)
      attach if Sketchup.active_model
      @timer = UI.start_timer(0.25, true) { tick }
      tick
      puts "SketchUp MCP 0.1.0 ready (manual startup, no network listener)."
    end
  end
end
LocalSketchupMCP.start
