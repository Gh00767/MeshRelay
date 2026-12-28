-- Rigs com Motor6D e animações: lê o rig para o Blender, grava KeyframeSequence e mostra a prévia em edição.
local KSP = game:GetService("KeyframeSequenceProvider")
local M = {}
local tocando

local function cf(c) return { c:GetComponents() } end

-- Motor6D (R6, rigs antigos) e AnimationConstraint (R15 novo) descritos do mesmo jeito
function M.juntas(rig)
	local r = {}
	for _, d in rig:GetDescendants() do
		if d:IsA("Motor6D") and d.Part0 and d.Part1 then
			table.insert(r, { inst = d, Part0 = d.Part0, Part1 = d.Part1, C0 = d.C0, C1 = d.C1 })
		elseif d:IsA("AnimationConstraint") then
			local a, b = d.Attachment0, d.Attachment1
			if a and b and a.Parent:IsA("BasePart") and b.Parent:IsA("BasePart") then
				table.insert(r, { inst = d, Part0 = a.Parent, Part1 = b.Parent, C0 = a.CFrame, C1 = b.CFrame })
			end
		end
	end
	return r
end

local function sequencias(rig)
	local r, pasta = {}, rig:FindFirstChild("AnimSaves")
	for _, k in (pasta and pasta:GetChildren() or {}) do
		if k:IsA("KeyframeSequence") then table.insert(r, k) end
	end
	return r
end
M.sequencias = sequencias

local function lerSequencia(ks)
	local chaves = {}
	for _, k in ks:GetKeyframes() do
		local poses = {}
		for _, d in k:GetDescendants() do
			if d:IsA("Pose") and d.Weight > 0 then poses[d.Name] = cf(d.CFrame) end
		end
		table.insert(chaves, { t = k.Time, poses = poses })
	end
	table.sort(chaves, function(a, b) return a.t < b.t end)
	return { nome = ks.Name, loop = ks.Loop, chaves = chaves }
end

function M.exportar(rig)
	local js = M.juntas(rig)
	assert(#js > 0, "selecione um personagem ou modelo com Motor6D ou AnimationConstraint")
	M.parar()
	local dados = { nome = rig.Name, juntas = {}, partes = {}, animacoes = {} }
	local pai, vistas = {}, {}
	for _, j in js do pai[j.Part1] = j end
	-- quadro de descanso: parte da raiz e ignora a pose atual
	local quadro = {}
	local function descanso(p)
		if quadro[p] then return quadro[p] end
		local j = pai[p]
		quadro[p] = j and descanso(j.Part0) * j.C0 * j.C1:Inverse() or p.CFrame
		return quadro[p]
	end
	for _, j in js do
		table.insert(dados.juntas, { nome = j.Part1.Name, pai = pai[j.Part0] and j.Part0.Name or nil, quadro = cf(descanso(j.Part0) * j.C0) })
		for _, p in { j.Part0, j.Part1 } do
			if not vistas[p] then
				vistas[p] = true
				table.insert(dados.partes, { nome = p.Name, tam = { p.Size.X, p.Size.Y, p.Size.Z }, cf = cf(descanso(p)) })
			end
		end
	end
	for _, ks in sequencias(rig) do table.insert(dados.animacoes, lerSequencia(ks)) end
	return dados
end

-- monta a KeyframeSequence na hierarquia das juntas e guarda em AnimSaves (mesmo nome = substitui)
function M.gravar(rig, an)
	local js = M.juntas(rig)
	assert(#js > 0, "o rig não tem juntas animáveis")
	assert(type(an.chaves) == "table" and #an.chaves > 0 and #an.chaves <= 3001, "animação vazia ou grande demais")
	local filhos, temPai = {}, {}
	for _, j in js do
		filhos[j.Part0] = filhos[j.Part0] or {}
		table.insert(filhos[j.Part0], j.Part1)
		temPai[j.Part1] = true
	end
	local ks = Instance.new("KeyframeSequence")
	ks.Name, ks.Loop = tostring(an.nome):sub(1, 60), an.loop == true
	for _, c in an.chaves do
		local k = Instance.new("Keyframe")
		k.Time = c.t
		local function pose(parte)
			local p = Instance.new("Pose")
			p.Name = parte.Name
			local v = c.poses[parte.Name]
			if v then p.CFrame = CFrame.new(table.unpack(v)) else p.Weight = 0 end
			for _, f in filhos[parte] or {} do p:AddSubPose(pose(f)) end
			return p
		end
		for _, j in js do
			if not temPai[j.Part0] and not k:FindFirstChild(j.Part0.Name) then k:AddPose(pose(j.Part0)) end
		end
		ks:AddKeyframe(k)
	end
	local pasta = rig:FindFirstChild("AnimSaves")
	if not pasta then
		pasta = Instance.new("Folder")
		pasta.Name = "AnimSaves"
		pasta.Parent = rig
	end
	local velha = pasta:FindFirstChild(ks.Name)
	if velha then velha.Parent = nil end -- o Desfazer traz de volta
	ks.Parent = pasta
	return ks
end

function M.parar()
	if not tocando then return end
	local t = tocando
	tocando = nil
	pcall(function() t.faixa:Stop(0) t.animador:StepAnimations(0.01) end)
	for _, j in t.juntas do j.inst.Transform = CFrame.identity end
	if t.criado then t.criado:Destroy() end
end

-- prévia em modo de edição; nada é publicado e o rig volta ao descanso no fim
function M.tocar(rig, ks)
	M.parar()
	local dono = rig:FindFirstChildWhichIsA("Humanoid") or rig:FindFirstChildWhichIsA("AnimationController")
	local criado
	if not dono then
		dono = Instance.new("AnimationController")
		dono.Archivable = false
		dono.Parent = rig
		criado = dono
	end
	local animador = dono:FindFirstChildWhichIsA("Animator")
	if not animador then
		animador = Instance.new("Animator")
		animador.Parent = dono
		criado = criado or animador
	end
	local anim = Instance.new("Animation")
	anim.AnimationId = KSP:RegisterKeyframeSequence(ks)
	local faixa = animador:LoadAnimation(anim)
	faixa.Looped = false
	faixa:Play(0)
	local eu = { faixa = faixa, animador = animador, juntas = M.juntas(rig), criado = criado }
	tocando = eu
	task.spawn(function()
		local fim = 0
		for _, k in ks:GetKeyframes() do fim = math.max(fim, k.Time) end
		local t, antes = 0, os.clock()
		while tocando == eu and t < fim do
			task.wait()
			local agora = os.clock()
			animador:StepAnimations(agora - antes)
			t += agora - antes
			antes = agora
		end
		if tocando == eu then M.parar() end
	end)
end

return M
