# encoding: utf-8
# Runs the bridge and the plugin inside SketchUp's own Ruby 3.2 with a fake SketchUp API.
$stdout.sync = true
require 'json'
require 'fileutils'
root = ARGV[0]
fails = []
check = lambda { |name, ok| puts "#{ok ? 'PASS' : 'FAIL'}: #{name}"; fails << name unless ok }

%w[bridge.rb camera.rb extension/launcher.rb].each do |f|
  begin
    RubyVM::InstructionSequence.compile_file(File.join(root, f)); check.call("syntax #{f}", true)
  rescue SyntaxError => e
    puts e.message; check.call("syntax #{f}", false)
  end
end

class Stub
  def initialize(*); end
  def method_missing(*, &b); self; end
  def respond_to_missing?(*) = true
  def visible? = false
end
module Sketchup
  class ModelObserver; end
  class AppObserver; end
  class Drawingelement; end
  class ComponentInstance; end
  class << self
    attr_accessor :model
    def active_model = @model
    def add_observer(_) = true
    def remove_observer(_) = true
    def platform = :platform_osx
  end
end
module UI
  Command = Stub; Toolbar = Stub; HtmlDialog = Stub
  @timers = []
  class << self
    attr_reader :timers
    def start_timer(*_, &b); @timers << b; @timers.length; end
    def stop_timer(_); end
    def menu(_) = Stub.new
  end
end
class FakeModel
  def initialize(path) = @path = path
  attr_reader :path
  def title = 'Test'
  def modified? = false
  def entities = []
  def selection = []
  def add_observer(_) = true
  def remove_observer(_) = true
end
$warnings = []
module Kernel
  def warn(*m) = $warnings.concat(m)
end

# --- 1. Plugin loads and reports status with NO model open (macOS case)
$LOAD_PATH.unshift(File.join(root, 'stubs'))
load File.join(root, 'extension', 'launcher.rb')
st = SketchupAIBridgeLauncher.status
check.call('plugin status works with no model open', st[:model_path].nil? && st[:state] == 'STOPPED')
check.call('plugin suggests python3 on macOS', st[:agent_command].start_with?('python3 "'))
status_file = File.join(root, 'var', 'launcher', "#{Process.pid}.status.json")
check.call('plugin wrote status file with no model open', File.file?(status_file))

# --- 2. Bridge starts with no model open and waits quietly
SketchupAIBridgeLauncher.start
bridge_tick = UI.timers.last
hb = File.join(root, 'var', 'queue', 'bridge.json')
3.times { bridge_tick.call }
check.call('bridge start with no model: no crash, no heartbeat yet', SketchupAIBridgeLauncher.running? && !File.exist?(hb))
check.call('no warnings while waiting for a model', $warnings.empty?)
puts $warnings.inspect unless $warnings.empty?

# --- 3. Model opens (path reported decomposed, as macOS may do)
nfc = '/Users/Бабушка/Модели/Мой дом, проёкт й.skp'
nfd = nfc.unicode_normalize(:nfd)
check.call('test paths really differ byte-wise', nfc != nfd)
Sketchup.model = FakeModel.new(nfd)
bridge_tick.call
beat = JSON.parse(File.read(hb, encoding: 'UTF-8'))
check.call('heartbeat appears after a model opens', beat['path'] == nfd && beat['pid'] == Process.pid)
check.call('plugin reports RUNNING', SketchupAIBridgeLauncher.status[:state] == 'RUNNING')

run = lambda do |payload|
  id = SecureRandom.hex(16)
  q = { job_id: id, created_at: Time.now.to_f, expires_at: Time.now.to_f + 30, bridge_session: beat['session_id'] }.merge(payload)
  File.write(File.join(root, 'var', 'queue', "#{id}.request.json"), JSON.generate(q))
  bridge_tick.call
  JSON.parse(File.read(File.join(root, 'var', 'queue', "#{id}.result.json"), encoding: 'UTF-8'))
end
info = run.call(action: 'model_info')
check.call('model_info completes', info['state'] == 'completed')
bind = { session_id: info['result']['session_id'], model_token: info['result']['model_token'] }
r = run.call(bind.merge(action: 'inspect', expected_path: nfc, parent_id: 0, offset: 0, limit: 10))
check.call('path typed composed (NFC) matches model path stored decomposed (NFD)', r['state'] == 'completed')
puts r.inspect unless r['state'] == 'completed'
r = run.call(bind.merge(action: 'inspect', expected_path: nfd, parent_id: 0, offset: 0, limit: 10))
check.call('identical path still matches', r['state'] == 'completed')
r = run.call(bind.merge(action: 'inspect', expected_path: '/Users/Бабушка/Модели/Другой.skp', parent_id: 0, offset: 0, limit: 10))
check.call('a different model path is still rejected', r['state'] == 'failed' && r['error'].include?('Model path mismatch'))
r = run.call(bind.merge(action: 'inspect', expected_path: nfc, model_token: 'wrong', parent_id: 0, offset: 0, limit: 10))
check.call('wrong model token is still rejected', r['state'] == 'failed')

# --- 4. All model windows closed again, then reopened
Sketchup.model = nil
LocalSketchupMCP::AppTracker.new.onActivateModel(nil)
3.times { bridge_tick.call }
check.call('closing the last model: no crash, no warnings', $warnings.empty?)
Sketchup.model = FakeModel.new('')
bridge_tick.call
info2 = run.call(action: 'model_info')
check.call('new unsaved model gets a new token', info2['state'] == 'completed' && info2['result']['model_token'] != info['result']['model_token'] && info2['result']['path'] == '')
SketchupAIBridgeLauncher.stop
check.call('stop works', !SketchupAIBridgeLauncher.running?)
puts $warnings.inspect unless $warnings.empty?
puts(fails.empty? ? "ALL RUBY CHECKS PASSED" : "FAILED: #{fails.inspect}")
exit(fails.empty? ? 0 : 1)
