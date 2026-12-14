# frozen_string_literal: true
require 'sketchup.rb'
require 'json'
require 'fileutils'
require 'securerandom'
module SketchupAIBridgeLauncher
  ROOT = File.expand_path('..', __dir__)
  DIRECTORY = File.join(ROOT, 'var', 'launcher')
  VERSION = '1.0.0'
  class << self
    def running?
      defined?(LocalSketchupMCP) && !!LocalSketchupMCP.instance_variable_get(:@timer)
    end
    def status
      heartbeat = begin
        JSON.parse(File.read(File.join(ROOT, 'var', 'queue', 'bridge.json')))
      rescue StandardError
        {}
      end
      own = heartbeat['pid'] == Process.pid
      age = own && heartbeat['heartbeat'] ? Time.now.to_f - heartbeat['heartbeat'] : nil
      state = running? ? (age && age < 5 ? 'RUNNING' : 'BUSY_OR_STALE') : 'STOPPED'
      { launcher_version: VERSION, pid: Process.pid, heartbeat: Time.now.to_f,
        state: state, bridge_heartbeat_age_seconds: age, bridge_session: own ? heartbeat['session_id'] : nil,
        model_path: Sketchup.active_model&.path, root: ROOT, error: @error,
        ui: 'Extensions > AI Bridge - Local SketchUp > Start AI Bridge / Status',
        purpose: 'Local AI control of SketchUp through MCP. Start bridge, then inspect model_info before editing.',
        agent_command: "#{Sketchup.platform == :platform_osx ? 'python3' : 'python'} \"#{File.join(ROOT, 'launcher.py')}\" start --pid #{Process.pid}" }
    end
    def atomic(path, value)
      temp = path + ".#{SecureRandom.hex(4)}.tmp"
      File.write(temp, JSON.generate(value))
      File.rename(temp, path)
    end
    def start
      @error = nil
      unless running?
        if defined?(LocalSketchupMCP)
          LocalSketchupMCP.start
        else
          load File.join(ROOT, 'bridge.rb')
        end
      end
      status
    rescue StandardError => e
      @error = "#{e.class}: #{e.message}"
      raise
    end
    def stop
      LocalSketchupMCP.stop if running?
      @error = nil
      status
    end
    def reload_bridge(request_time = Time.now.to_f)
      if defined?(LocalSketchupMCP)
        raise 'Bridge busy; reload refused' if LocalSketchupMCP.instance_variable_get(:@busy)
        finished = LocalSketchupMCP.instance_variable_get(:@last_command_finished_at)
        raise 'A bridge command ran after reload was requested; inspect and retry' if finished && finished > request_time
      end
      raise 'Queued bridge commands; reload refused' unless Dir.glob(File.join(ROOT, 'var', 'queue', '*.request.json')).empty?
      %w[camera.rb bridge.rb].each { |name| RubyVM::InstructionSequence.compile_file(File.join(ROOT, name)) }
      model_before = Sketchup.active_model
      path_before = model_before.path
      dirty_before = model_before.modified?
      load File.join(ROOT, 'bridge.rb')
      raise 'Unexpected model change' unless Sketchup.active_model == model_before && model_before.path == path_before && model_before.modified? == dirty_before
      @error = nil
      status
    rescue StandardError, SyntaxError => e
      @error = "#{e.class}: #{e.message}"
      raise
    end
    def tick
      return if @ticking
      @ticking = true
      begin
        Dir.glob(File.join(DIRECTORY, "#{Process.pid}-*.request.json")).sort.each do |path|
          id = File.basename(path).delete_suffix('.request.json')
          next unless id.match?(/\A\d+-[0-9a-f]{32}\z/)
          claimed = File.join(DIRECTORY, id + '.claimed.json')
          next if File.exist?(claimed)
          File.rename(path, claimed)
          begin
            request = JSON.parse(File.read(claimed))
            raise 'Target PID mismatch' unless request['pid'] == Process.pid
            raise 'Expired request' unless request['expires_at'].is_a?(Numeric) && Time.now.to_f <= request['expires_at'] && request['expires_at'] <= Time.now.to_f + 30
            raise 'Unsupported action' unless %w[start reload].include?(request['action'])
            if request['action'] == 'reload'
              raise 'Session changed; reload refused' unless request['session_id'] == status[:bridge_session]
              raise 'Missing request creation time' unless request['created_at'].is_a?(Numeric)
              value = reload_bridge(request['created_at'])
            else
              value = start
            end
            atomic(File.join(DIRECTORY, id + '.result.json'), {ok: true, status: value})
          rescue StandardError, SyntaxError => e
            atomic(File.join(DIRECTORY, id + '.result.json'), {ok: false, error: e.message})
          end
        end
        current = status
        atomic(File.join(DIRECTORY, "#{Process.pid}.status.json"), current)
        @dialog.execute_script("updateStatus(#{JSON.generate(current)})") if @dialog && @dialog.visible?
      rescue StandardError => e
        @error = "#{e.class}: #{e.message}"
        warn "AI Bridge launcher: #{@error}"
      ensure
        @ticking = false
      end
    end
    def show_status
      unless @dialog
        @dialog = UI::HtmlDialog.new(dialog_title: 'AI Bridge - SketchUp status and controls', preferences_key: 'SketchupAIBridgeStatus', scrollable: true, resizable: true, width: 650, height: 560, style: UI::HtmlDialog::STYLE_DIALOG)
        @dialog.set_html(<<~HTML)
          <!doctype html><html lang="en"><meta charset="utf-8"><title>AI Bridge - SketchUp</title>
          <style>body{font:16px Arial;padding:24px;background:#f7f8fa;color:#182330}h1{font-size:24px}button{padding:12px;margin:5px 8px 5px 0;font-size:16px}pre{white-space:pre-wrap;word-break:break-all;font-size:12px}#state{font-size:22px;font-weight:bold}</style>
          <h1>AI Bridge - Local SketchUp</h1>
          <p>Connect an AI assistant to this SketchUp model through the local MCP bridge.</p>
          <p id="state" role="status">Reading status...</p>
          <button onclick="sketchup.startBridge()">Start AI Bridge</button>
          <button onclick="sketchup.refreshStatus()">Refresh status</button>
          <button onclick="sketchup.stopBridge()">Stop AI Bridge</button>
          <button onclick="sketchup.reloadBridge()">Reload Bridge</button>
          <p>Start is safe to press again: an active session is kept. The Ruby Console may stay closed.</p>
          <p><b>For AI agents:</b> Start, verify RUNNING, then call model_info.
          Bind edits to its session_id, model_token and path. Do not replay timed-out edits.</p>
          <p>No bridge auto-start. This panel and a local start-only launcher are available after SketchUp loads the extension.</p>
          <pre id="details"></pre>
          <script>function updateStatus(s){document.getElementById('state').textContent=s.state+(s.error?' - '+s.error:'');document.getElementById('details').textContent=JSON.stringify(s,null,2)}</script>
          </html>
        HTML
        @dialog.add_action_callback('startBridge') { begin; start; rescue StandardError; end; tick }
        @dialog.add_action_callback('stopBridge') { stop; tick }
        @dialog.add_action_callback('reloadBridge') { begin; reload_bridge; rescue StandardError, SyntaxError; end; tick }
        @dialog.add_action_callback('refreshStatus') { tick }
        @dialog.set_on_closed { @dialog = nil }
      end
      @dialog.show
      tick
    end
    def install
      return if @installed
      FileUtils.mkdir_p(DIRECTORY)
      menu = UI.menu('Extensions').add_submenu('AI Bridge - Local SketchUp')
      start_cmd = UI::Command.new('Start AI Bridge') { begin; start; rescue StandardError; end; show_status }
      start_cmd.tooltip = 'Start AI Bridge - local MCP control for AI assistants'
      start_cmd.status_bar_text = 'Start the local SketchUp AI bridge without Ruby Console; an active session is preserved.'
      status_cmd = UI::Command.new('AI Bridge Status') { show_status }
      status_cmd.tooltip = 'AI Bridge Status - inspect connection, model and agent instructions'
      [start_cmd, status_cmd].each_with_index do |cmd, i|
        icon = File.join(__dir__, i == 0 ? 'start.png' : 'status.png')
        cmd.small_icon = icon; cmd.large_icon = icon
        menu.add_item(cmd)
      end
      menu.add_item('Stop AI Bridge') { stop; show_status }
      @toolbar = UI::Toolbar.new('AI Bridge - Local SketchUp')
      @toolbar.add_item(start_cmd); @toolbar.add_item(status_cmd); @toolbar.show
      @installed = true
      @timer = UI.start_timer(1.0, true) { tick }
      tick
    end
    def install_reload_menu
      return if @reload_installed
      UI.menu('Extensions').add_item('Reload AI Bridge') { begin; reload_bridge; rescue StandardError, SyntaxError; end; show_status }
      @reload_installed = true
    end
  end
  install
  install_reload_menu
end
