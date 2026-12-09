// LightPilot module for Bitfocus Companion.
// Talks to LightPilot's HTTP API (the same one the phone controller uses) and polls /api/status
// for button feedback and variables.
const { InstanceBase, InstanceStatus, Regex, combineRgb, runEntrypoint } = require('@companion-module/base')

const VIBES = [
	{ id: 'auto', label: 'Auto (by music)' },
	{ id: 'intro', label: 'Intro' },
	{ id: 'opener', label: 'Opener' },
	{ id: 'club', label: 'Club' },
	{ id: 'rave', label: 'Rave' },
	{ id: 'sicko', label: 'Sicko Mode' },
]
const HARMONIES = ['auto', 'same', 'analogous', 'complement', 'split', 'triad'].map((id) => ({ id, label: id }))
const ONOFF = [
	{ id: 'toggle', label: 'Toggle' },
	{ id: 'on', label: 'On' },
	{ id: 'off', label: 'Off' },
]
const RED = combineRgb(255, 60, 90)
const GREEN = combineRgb(31, 122, 63)
const AMBER = combineRgb(255, 176, 32)
const WHITE = combineRgb(255, 255, 255)
const BLACK = combineRgb(0, 0, 0)
const GREY = combineRgb(40, 40, 50)

class LightPilotInstance extends InstanceBase {
	constructor(internal) {
		super(internal)
		this.state = {}
		this.cues = []
		this.positions = []
		this.timer = null
	}

	async init(config) {
		this.config = config
		this.updateStatus(InstanceStatus.Connecting)
		this.defineAll()
		this.startPolling()
	}

	async destroy() {
		if (this.timer) clearTimeout(this.timer)
		this.timer = null
	}

	async configUpdated(config) {
		this.config = config
		if (this.timer) clearTimeout(this.timer)
		this.updateStatus(InstanceStatus.Connecting)
		this.startPolling()
	}

	getConfigFields() {
		return [
			{
				type: 'static-text',
				id: 'info',
				width: 12,
				label: 'LightPilot',
				value:
					'Enter the address of the computer running LightPilot (shown on its start page and in Settings). Use 127.0.0.1 if Companion runs on the same computer.',
			},
			{ type: 'textinput', id: 'host', label: 'LightPilot computer IP', width: 8, default: '127.0.0.1', regex: Regex.HOSTNAME },
			{ type: 'number', id: 'port', label: 'Port', width: 4, default: 8080, min: 1, max: 65535 },
			{ type: 'textinput', id: 'pin', label: 'Control PIN (only if you set one in LightPilot)', width: 6, default: '' },
			{ type: 'number', id: 'poll', label: 'Feedback refresh (ms)', width: 6, default: 400, min: 150, max: 5000 },
		]
	}

	// ------------------------------------------------------------ HTTP
	base() {
		return `http://${this.config.host || '127.0.0.1'}:${this.config.port || 8080}`
	}

	async call(path) {
		const pin = (this.config.pin || '').trim()
		const url = `${this.base()}/api/${path}${pin ? (path.includes('?') ? '&' : '?') + 'pin=' + encodeURIComponent(pin) : ''}`
		try {
			const r = await fetch(url, { signal: AbortSignal.timeout(2500) })
			const j = await r.json().catch(() => ({}))
			if (!r.ok) {
				this.log('warn', `${path}: ${j.error || r.status}`)
				return null
			}
			if (j && j.section !== undefined) this.applyStatus(j)
			return j
		} catch (e) {
			this.log('error', `${path}: ${e.message}`)
			return null
		}
	}

	startPolling() {
		const tick = async () => {
			const pin = (this.config.pin || '').trim()
			try {
				const r = await fetch(`${this.base()}/api/status${pin ? '?pin=' + encodeURIComponent(pin) : ''}`, {
					signal: AbortSignal.timeout(2000),
				})
				if (r.status === 401) {
					this.updateStatus(InstanceStatus.BadConfig, 'Wrong or missing PIN')
				} else if (r.ok) {
					this.applyStatus(await r.json())
					this.updateStatus(InstanceStatus.Ok)
				} else {
					this.updateStatus(InstanceStatus.UnknownWarning, `HTTP ${r.status}`)
				}
			} catch (e) {
				this.updateStatus(InstanceStatus.ConnectionFailure, 'LightPilot not reachable')
			}
			this.timer = setTimeout(tick, Math.max(150, this.config.poll || 400))
		}
		tick()
	}

	applyStatus(s) {
		this.state = s
		const cues = s.cues || []
		const positions = s.positions || []
		if (JSON.stringify(cues) !== JSON.stringify(this.cues) || JSON.stringify(positions) !== JSON.stringify(this.positions)) {
			this.cues = cues
			this.positions = positions
			this.defineAll() // dropdowns and presets follow the show's cues and positions
		}
		this.setVariableValues({
			section: s.section,
			bpm: s.bpm,
			vibe: s.style,
			cue: s.cue || '',
			next_cue: s.next_cue || '',
			position: s.position || '',
			autopilot: s.autopilot ? 'on' : 'off',
			blackout: s.blackout ? 'on' : 'off',
			blinder: s.blinder ? 'on' : 'off',
			strobe: s.strobe ? 'on' : 'off',
			fog: s.fog ? 'on' : 'off',
			haze: s.haze,
			bubbles: s.bubbles ? 'on' : 'off',
			co2: s.co2 ? 'on' : 'off',
			sparks_armed: s.sparks_armed ? 'ARMED' : 'safe',
			sparks_armed_left: s.sparks_armed_left || 0,
			warning: s.warning || '',
		})
		this.checkFeedbacks()
	}

	// ------------------------------------------------------------ definitions
	defineAll() {
		this.setVariableDefinitions([
			['section', 'Song section (groove, drop...)'],
			['bpm', 'BPM'],
			['vibe', 'Vibe'],
			['cue', 'Cue playing'],
			['next_cue', 'Next cue (GO)'],
			['position', 'Mover position'],
			['autopilot', 'Autopilot on/off'],
			['blackout', 'Blackout on/off'],
			['blinder', 'Blinder on/off'],
			['strobe', 'Strobe on/off'],
			['fog', 'Fog on/off'],
			['haze', 'Haze level (%)'],
			['bubbles', 'Bubbles on/off'],
			['co2', 'CO2 firing'],
			['sparks_armed', 'Cold sparks armed'],
			['sparks_armed_left', 'Seconds of arming left'],
			['warning', 'Warning from LightPilot'],
		].map(([variableId, name]) => ({ variableId, name })))
		this.setActionDefinitions(this.actions())
		this.setFeedbackDefinitions(this.feedbacks())
		this.setPresetDefinitions(this.presets())
	}

	actions() {
		const cueChoices = this.cues.map((c) => ({ id: c, label: c }))
		const posChoices = [{ id: '__release', label: '(release position)' }, ...this.positions.map((p) => ({ id: p, label: p }))]
		const enc = encodeURIComponent
		const simple = (name, path) => ({ name, options: [], callback: async () => this.call(path) })
		return {
			go: simple('Cue: GO (next cue)', 'go'),
			back: simple('Cue: Back (previous cue)', 'back'),
			release: simple('Cue: Back to party (release)', 'release'),
			cue: {
				name: 'Cue: fire by name',
				options: [
					{ type: 'dropdown', id: 'cue', label: 'Cue', choices: cueChoices, default: cueChoices[0]?.id ?? '', allowCustom: true },
				],
				callback: async (a) => this.call('cue/' + enc(a.options.cue)),
			},
			position: {
				name: 'Movers: go to position',
				options: [{ type: 'dropdown', id: 'pos', label: 'Position', choices: posChoices, default: '__release', allowCustom: true }],
				callback: async (a) => this.call('position/' + (a.options.pos === '__release' ? 'release' : enc(a.options.pos))),
			},
			perf: {
				name: 'Blinder / Strobe / Blackout',
				description: 'Use Press on the button down and Release on the button up to follow the Flash / Toggle / Bump setting in LightPilot.',
				options: [
					{
						type: 'dropdown',
						id: 'what',
						label: 'Button',
						default: 'blinder',
						choices: [
							{ id: 'blinder', label: 'Blinder' },
							{ id: 'strobe', label: 'Strobe' },
							{ id: 'blackout', label: 'Blackout' },
						],
					},
					{
						type: 'dropdown',
						id: 'how',
						label: 'Action',
						default: 'press',
						choices: [
							{ id: 'press', label: 'Press (follows LightPilot button setting)' },
							{ id: 'release', label: 'Release' },
							{ id: 'on', label: 'Force on' },
							{ id: 'off', label: 'Force off' },
							{ id: 'toggle', label: 'Toggle' },
						],
					},
				],
				callback: async (a) => this.call(`${a.options.what}/${a.options.how}`),
			},
			strobe_pattern: {
				name: 'Strobe pattern',
				description: 'Hold a strobe pattern (Press on button down, Release on button up), or set the pattern the Strobe button uses.',
				options: [
					{
						type: 'dropdown',
						id: 'pattern',
						label: 'Pattern',
						default: 'chase',
						choices: [
							{ id: 'all', label: 'All together' },
							{ id: 'chase', label: 'Chase (left to right)' },
							{ id: 'alternate', label: 'Alternate (left / right)' },
							{ id: 'random', label: 'Random' },
						],
					},
					{
						type: 'dropdown',
						id: 'how',
						label: 'Action',
						default: 'press',
						choices: [
							{ id: 'press', label: 'Press (strobe on in this pattern)' },
							{ id: 'release', label: 'Release (strobe off)' },
							{ id: 'set', label: 'Set as the Strobe button pattern' },
						],
					},
				],
				callback: async (a) =>
					this.call(a.options.how === 'set' ? `strobe/${a.options.pattern}` : `strobe/${a.options.pattern}/${a.options.how}`),
			},
			vibe: {
				name: 'Vibe',
				options: [{ type: 'dropdown', id: 'vibe', label: 'Vibe', choices: VIBES, default: 'club' }],
				callback: async (a) => this.call('vibe/' + a.options.vibe),
			},
			autopilot: {
				name: 'Autopilot on/off',
				options: [{ type: 'dropdown', id: 'v', label: 'State', choices: ONOFF, default: 'toggle' }],
				callback: async (a) => this.call('autopilot/' + a.options.v),
			},
			next: simple('Autopilot: next look now', 'next'),
			master: {
				name: 'Master brightness',
				options: [{ type: 'number', id: 'v', label: 'Level (%)', default: 100, min: 0, max: 100 }],
				callback: async (a) => this.call('master/' + a.options.v),
			},
			color: {
				name: 'Manual color (turns autopilot off)',
				options: [{ type: 'colorpicker', id: 'c', label: 'Color', default: combineRgb(255, 90, 0) }],
				callback: async (a) => {
					const c = a.options.c
					const hex = [(c >> 16) & 255, (c >> 8) & 255, c & 255].map((x) => x.toString(16).padStart(2, '0')).join('')
					return this.call('color/' + hex)
				},
			},
			harmony: {
				name: "Colors: how groups' palettes relate",
				options: [{ type: 'dropdown', id: 'h', label: 'Harmony', choices: HARMONIES, default: 'auto' }],
				callback: async (a) => this.call('harmony/' + a.options.h),
			},
			fog: {
				name: 'Fog',
				options: [
					{
						type: 'dropdown',
						id: 'how',
						label: 'Action',
						default: 'burst',
						choices: [
							{ id: 'burst', label: 'Burst' },
							{ id: 'on', label: 'On (hold)' },
							{ id: 'off', label: 'Off' },
							{ id: 'auto', label: 'Auto fog on drops: toggle' },
							{ id: 'timer', label: 'Fog timer: toggle' },
						],
					},
					{ type: 'number', id: 'secs', label: 'Burst seconds', default: 3, min: 0.5, max: 30 },
				],
				callback: async (a) => {
					const o = a.options
					if (o.how === 'burst') return this.call('fog/burst/' + o.secs)
					if (o.how === 'auto') return this.call('autofog/toggle')
					if (o.how === 'timer') return this.call('fogtimer/toggle')
					return this.call('fog/' + o.how)
				},
			},
			foglevel: {
				name: 'Fog blast thickness',
				options: [{ type: 'number', id: 'v', label: 'Thickness (%)', default: 100, min: 5, max: 100 }],
				callback: async (a) => this.call('foglevel/' + a.options.v),
			},
			haze: {
				name: 'Haze thickness',
				options: [{ type: 'number', id: 'v', label: 'Level (%)', default: 40, min: 0, max: 100 }],
				callback: async (a) => this.call('haze/' + a.options.v),
			},
			fan: {
				name: 'Fan speed',
				options: [
					{ type: 'checkbox', id: 'auto', label: 'Auto (follow haze)', default: false },
					{ type: 'number', id: 'v', label: 'Speed (%)', default: 50, min: 0, max: 100 },
				],
				callback: async (a) => this.call('fan/' + (a.options.auto ? 'auto' : a.options.v)),
			},
			bubbles: {
				name: 'Bubbles',
				options: [{ type: 'dropdown', id: 'v', label: 'State', choices: ONOFF, default: 'toggle' }],
				callback: async (a) => this.call('bubbles/' + a.options.v),
			},
			co2: {
				name: 'CO2',
				description: 'Press / Release for hold (cuts out after 5 s), or a timed blast.',
				options: [
					{
						type: 'dropdown',
						id: 'how',
						label: 'Action',
						default: 'burst',
						choices: [
							{ id: 'burst', label: 'Blast' },
							{ id: 'press', label: 'Press (hold)' },
							{ id: 'release', label: 'Release' },
							{ id: 'auto', label: 'Auto CO2 on drops: toggle' },
						],
					},
					{ type: 'number', id: 'secs', label: 'Blast seconds (0 = LightPilot setting)', default: 0, min: 0, max: 3, step: 0.1 },
				],
				callback: async (a) => {
					const o = a.options
					if (o.how === 'burst') return this.call('co2/burst' + (o.secs > 0 ? '/' + o.secs : ''))
					if (o.how === 'auto') return this.call('co2/auto/toggle')
					return this.call('co2/' + o.how)
				},
			},
			sparks: {
				name: 'Cold sparks',
				description: 'Sparks only fire when armed. Arming lasts 5 minutes.',
				options: [
					{
						type: 'dropdown',
						id: 'how',
						label: 'Action',
						default: 'arm',
						choices: [
							{ id: 'arm', label: 'Arm' },
							{ id: 'disarm', label: 'Disarm' },
							{ id: 'fire', label: 'Fire for seconds' },
							{ id: 'hold_on', label: 'Hold: start (press)' },
							{ id: 'hold_off', label: 'Hold: stop (release)' },
						],
					},
					{ type: 'number', id: 'secs', label: 'Fire seconds', default: 3, min: 0.5, max: 5, step: 0.5 },
				],
				callback: async (a) => {
					const o = a.options
					if (o.how === 'fire') return this.call('sparks/fire/' + o.secs)
					if (o.how === 'hold_on') return this.call('sparks/hold/on')
					if (o.how === 'hold_off') return this.call('sparks/hold/off')
					return this.call('sparks/' + o.how)
				},
			},
			stop: simple('Stop all effects', 'stop'),
			custom: {
				name: 'Custom command',
				description: 'Any LightPilot command path, for example "pool/neon" or "palette/auto". See docs/CONTROLLERS.md.',
				options: [{ type: 'textinput', id: 'path', label: 'Path', default: 'status' }],
				callback: async (a) => this.call(String(a.options.path).replace(/^\/+/, '').replace(/^api\//, '')),
			},
		}
	}

	feedbacks() {
		const flag = (name, key, bg) => ({
			type: 'boolean',
			name,
			defaultStyle: { bgcolor: bg, color: WHITE },
			options: [],
			callback: () => !!this.state[key],
		})
		return {
			blackout: flag('Blackout is on', 'blackout', RED),
			blinder: flag('Blinder is on', 'blinder', AMBER),
			strobe: flag('Strobe is on', 'strobe', AMBER),
			autopilot: flag('Autopilot is on', 'autopilot', GREEN),
			fog: flag('Fog is on', 'fog', combineRgb(90, 90, 140)),
			bubbles: flag('Bubbles are on', 'bubbles', combineRgb(40, 120, 200)),
			co2: flag('CO2 is firing', 'co2', combineRgb(120, 170, 220)),
			sparks_armed: flag('Cold sparks are ARMED', 'sparks_armed', RED),
			vibe: {
				type: 'boolean',
				name: 'Vibe is',
				defaultStyle: { bgcolor: GREEN, color: WHITE },
				options: [{ type: 'dropdown', id: 'vibe', label: 'Vibe', choices: VIBES.filter((v) => v.id !== 'auto'), default: 'club' }],
				callback: (f) => this.state.style === f.options.vibe,
			},
			cue: {
				type: 'boolean',
				name: 'Cue is playing',
				defaultStyle: { bgcolor: GREEN, color: WHITE },
				options: [{ type: 'textinput', id: 'cue', label: 'Cue name', default: '' }],
				callback: (f) => !!f.options.cue && this.state.cue === f.options.cue,
			},
			next_cue: {
				type: 'boolean',
				name: 'Cue is next (GO will fire it)',
				defaultStyle: { bgcolor: combineRgb(60, 60, 20), color: WHITE },
				options: [{ type: 'textinput', id: 'cue', label: 'Cue name', default: '' }],
				callback: (f) => !!f.options.cue && this.state.next_cue === f.options.cue && this.state.cue !== f.options.cue,
			},
			position: {
				type: 'boolean',
				name: 'Movers are at position',
				defaultStyle: { bgcolor: GREEN, color: WHITE },
				options: [{ type: 'textinput', id: 'pos', label: 'Position name', default: '' }],
				callback: (f) => !!f.options.pos && this.state.position === f.options.pos,
			},
		}
	}

	presets() {
		const p = {}
		const style = (text, bg = GREY, size = '14') => ({ text, size, color: WHITE, bgcolor: bg })
		const btn = (id, category, name, text, down, up = [], feedbacks = [], bg) => {
			p[id] = { type: 'button', category, name, style: style(text, bg), steps: [{ down, up }], feedbacks }
		}
		const fb = (feedbackId, bgcolor, options = {}) => ({ feedbackId, options, style: { bgcolor, color: WHITE } })
		btn('go', 'Show', 'GO', 'GO\n$(lightpilot:next_cue)', [{ actionId: 'go', options: {} }], [], [], GREEN)
		btn('back', 'Show', 'Back', 'BACK', [{ actionId: 'back', options: {} }])
		btn('release', 'Show', 'Back to party', 'BACK TO\nPARTY', [{ actionId: 'release', options: {} }])
		btn('next', 'Show', 'Next look', 'NEXT\nLOOK', [{ actionId: 'next', options: {} }])
		btn('auto', 'Show', 'Autopilot', 'AUTO', [{ actionId: 'autopilot', options: { v: 'toggle' } }], [], [fb('autopilot', GREEN)])
		btn('stop', 'Show', 'Stop all effects', 'STOP\nFX', [{ actionId: 'stop', options: {} }], [], [], RED)
		btn('status', 'Show', 'Section and BPM', '$(lightpilot:section)\n$(lightpilot:bpm) BPM', [], [], [], BLACK)
		for (const [what, label, color] of [['blinder', 'BLINDER', AMBER], ['strobe', 'STROBE', AMBER], ['blackout', 'BLACKOUT', RED]]) {
			btn(what, 'Performance', label, label, [{ actionId: 'perf', options: { what, how: 'press' } }],
				[{ actionId: 'perf', options: { what, how: 'release' } }], [fb(what, color)])
		}
		for (const [p, label] of [['chase', 'STROBE\nCHASE'], ['alternate', 'STROBE\nALT'], ['random', 'STROBE\nRANDOM']]) {
			btn('strobe_' + p, 'Performance', 'Strobe ' + p, label, [{ actionId: 'strobe_pattern', options: { pattern: p, how: 'press' } }],
				[{ actionId: 'strobe_pattern', options: { pattern: p, how: 'release' } }], [fb('strobe', AMBER)])
		}
		for (const v of VIBES) {
			btn('vibe_' + v.id, 'Vibe', v.label, v.label.toUpperCase(), [{ actionId: 'vibe', options: { vibe: v.id } }], [],
				v.id === 'auto' ? [] : [{ feedbackId: 'vibe', options: { vibe: v.id }, style: { bgcolor: GREEN, color: WHITE } }])
		}
		btn('fog3', 'Effects', 'Fog 3 s', 'FOG\n3s', [{ actionId: 'fog', options: { how: 'burst', secs: 3 } }], [], [fb('fog', combineRgb(90, 90, 140))])
		btn('foghold', 'Effects', 'Fog (hold)', 'FOG\nhold', [{ actionId: 'fog', options: { how: 'on', secs: 3 } }],
			[{ actionId: 'fog', options: { how: 'off', secs: 3 } }], [fb('fog', combineRgb(90, 90, 140))])
		btn('autofog', 'Effects', 'Auto fog', 'AUTO\nFOG', [{ actionId: 'fog', options: { how: 'auto', secs: 3 } }])
		for (const h of [0, 40, 80]) btn('haze' + h, 'Effects', `Haze ${h}%`, `HAZE\n${h}%`, [{ actionId: 'haze', options: { v: h } }])
		btn('bubbles', 'Effects', 'Bubbles', 'BUBBLES', [{ actionId: 'bubbles', options: { v: 'toggle' } }], [], [fb('bubbles', combineRgb(40, 120, 200))])
		btn('co2', 'Effects', 'CO2 blast', 'CO2\nBLAST', [{ actionId: 'co2', options: { how: 'burst', secs: 0 } }], [], [fb('co2', combineRgb(120, 170, 220))])
		btn('co2hold', 'Effects', 'CO2 (hold)', 'CO2\nhold', [{ actionId: 'co2', options: { how: 'press', secs: 0 } }],
			[{ actionId: 'co2', options: { how: 'release', secs: 0 } }], [fb('co2', combineRgb(120, 170, 220))])
		btn('arm', 'Cold sparks', 'Arm sparks', 'ARM\nSPARKS\n$(lightpilot:sparks_armed_left)', [{ actionId: 'sparks', options: { how: 'arm', secs: 3 } }], [],
			[fb('sparks_armed', RED)])
		btn('disarm', 'Cold sparks', 'Disarm sparks', 'DISARM', [{ actionId: 'sparks', options: { how: 'disarm', secs: 3 } }])
		btn('fire', 'Cold sparks', 'Fire sparks (hold)', 'FIRE\nhold', [{ actionId: 'sparks', options: { how: 'hold_on', secs: 3 } }],
			[{ actionId: 'sparks', options: { how: 'hold_off', secs: 3 } }], [], combineRgb(90, 20, 20))
		btn('fire3', 'Cold sparks', 'Fire sparks 3 s', 'FIRE\n3s', [{ actionId: 'sparks', options: { how: 'fire', secs: 3 } }], [], [], combineRgb(90, 20, 20))
		for (const m of [100, 50, 0]) btn('master' + m, 'Master', `Master ${m}%`, `MASTER\n${m}%`, [{ actionId: 'master', options: { v: m } }])
		this.cues.forEach((c, i) => {
			btn('cue_' + i, 'Cues (this show)', c, c, [{ actionId: 'cue', options: { cue: c } }], [],
				[fb('cue', GREEN, { cue: c }), fb('next_cue', combineRgb(60, 60, 20), { cue: c })])
		})
		this.positions.forEach((pos, i) => {
			btn('pos_' + i, 'Positions (this show)', pos, pos, [{ actionId: 'position', options: { pos } }], [], [fb('position', GREEN, { pos })])
		})
		btn('pos_release', 'Positions (this show)', 'Release position', 'RELEASE\nPOSITION', [{ actionId: 'position', options: { pos: '__release' } }])
		return p
	}
}

runEntrypoint(LightPilotInstance, [])
