-- MeshRelay: plugin do Roblox Studio. Troca modelos com o Blender em qualquer jogo.
if not game:GetService("RunService"):IsEdit() then return end
local Http = game:GetService("HttpService")
local Historico = game:GetService("ChangeHistoryService")
local Selecao = game:GetService("Selection")
local CS = game:GetService("CollectionService")
local N = require(script.Parent.Nucleo)
local E = require(script.Parent.Exportar)
local A = require(script.Parent.Animacoes)
local ultimaAnim
local I = require(script.Parent.Interface)
local NOME = "MeshRelay"

local barra = plugin:CreateToolbar(NOME)
local ultimoErro
local botao = barra:CreateButton("MeshRelayAbrir", "Troca modelos com o Blender", "", NOME)
botao.ClickableWhenViewportHidden = true
local painel = plugin:CreateDockWidgetPluginGui("MeshRelay", DockWidgetPluginGuiInfo.new(Enum.InitialDockState.Right, false, false, 340, 560, 260, 320))
painel.Name, painel.Title, painel.ZIndexBehavior = "MeshRelay", NOME, Enum.ZIndexBehavior.Sibling

-- ---------- preferências (as permissões não entram no que um envio pode mudar) ----------
local opc = { modo = "todas", pertoDaCamera = true, materiais = true, colisao = "simples", ancorado = true, posicaoBlender = false, apagar = false }
local perm = { agentes = false, saldo = 0 }
local historico = {}
do
	local g = plugin:GetSetting("BB3_opcoes")
	if type(g) == "table" then for k, v in opc do if type(g[k]) == type(v) then opc[k] = g[k] end end end
	local h = plugin:GetSetting("BB3_historico")
	if type(h) == "table" then historico = h end
end

local ligado, ocupado, cancelou, conectado = false, false, false, false
local lote, info, plano, feitoId
local meus = {} -- operações pedidas por cliques neste painel
local sessao = Http:GenerateGUID(false):gsub("-", "")
local donoTipo, donoId, donoAviso = N.dono()
local prefixo = "BB2_" .. donoTipo .. donoId .. "_"
local jogo = game.Name:sub(1, 40)
-- conectado e agentes valem por lugar: ligar numa Baseplate não liga no jogo ao lado
local chaveLugar = game.PlaceId > 0 and ("MR_lugar_" .. game.PlaceId)
	or (not game.Name:match("^Place%d*$") and ("MR_lugar_" .. game.Name) or nil)
local lugar = chaveLugar and plugin:GetSetting(chaveLugar)
if type(lugar) ~= "table" then lugar = {} end
lugar.agentes = nil -- permissão vale só nesta sessão do Studio
local function guardarLugar() if chaveLugar then plugin:SetSetting(chaveLugar, lugar) end end
local sinc = { modo = "manual", pausado = false, pendentes = 0 }
local ui
local opsRemotas, autoLigado = {}, false
local estadoTexto, estadoTom = "Desligado", "cinza"

-- corta sem partir um caractere: texto quebrado faz o Studio descartar a configuração inteira
local function cortar(s, n)
	if #s <= n then return s end
	while n > 0 and string.byte(s, n + 1) >= 128 and string.byte(s, n + 1) < 192 do n -= 1 end
	return s:sub(1, n)
end

-- segunda cópia do que precisa sobreviver ao Studio, guardada pelo Blender (nunca permissões nem saldo)
local memoria, aEnviar, enviando = nil, {}, false
local function lerMemoria()
	local ok, r = pcall(function() return Http:JSONDecode(N.pedir("/memoria")).studio end)
	if ok and type(r) == "table" then memoria = r end
	return ok, r
end
local function lembrar(k, v)
	aEnviar[k] = v
	if memoria then memoria[k] = v end
	if enviando then return end
	enviando = true
	task.spawn(function()
		while next(aEnviar) do
			local dados = table.clone(aEnviar)
			if pcall(N.pedir, "/memoria", { sessao = sessao, dados = dados }) then
				for chave, valor in dados do if aEnviar[chave] == valor then aEnviar[chave] = nil end end
			else task.wait(5) end
		end
		enviando = false
	end)
end

local function anotar(tipo, texto, erro)
	table.insert(historico, 1, { q = os.time(), t = tipo, m = cortar(texto, 300), e = erro == true })
	while #historico > 40 do table.remove(historico) end
	plugin:SetSetting("BB3_historico", historico)
end

local function vinculados()
	local r = {}
	for _, i in CS:GetTagged(N.TAG) do
		if i:IsDescendantOf(game) and i:GetAttribute("BB_Id") then
			local p, raiz = i.Parent, true
			while p and p ~= game do
				if p:GetAttribute("BB_Id") then raiz = false break end
				p = p.Parent
			end
			if raiz then table.insert(r, i) end
		end
	end
	table.sort(r, function(a, b) return a.Name:lower() < b.Name:lower() end)
	return r
end

local function rigSelecionado()
	local i = Selecao:Get()[1]
	while i and i ~= workspace and not (i:IsA("Model") and #A.juntas(i) > 0) do i = i.Parent end
	if not i or i == workspace then return nil end
	return { inst = i, nome = i.Name, juntas = #A.juntas(i), animacoes = A.sequencias(i) }
end

local function pintar()
	if not ui then return end
	ui:desenhar({ rig = rigSelecionado(), estado = estadoTexto, tom = estadoTom, ligado = ligado, conectado = conectado, ocupado = ocupado, lote = lote, info = info, plano = plano,
		feito = info ~= nil and feitoId == info.id, opc = opc, perm = perm, historico = historico, ops = opsRemotas, auto = autoLigado, sinc = sinc,
		modelos = vinculados(), dono = donoTipo, aviso = donoAviso })
end
local function dizer(t, tom) if t ~= estadoTexto or tom ~= estadoTom then estadoTexto, estadoTom = t, tom pintar() end end

local function gravar(nome, f)
	local g = Historico:TryBeginRecording(nome)
	assert(g, "O Studio está ocupado com outra ação. Termine-a e tente de novo")
	local ok, r = pcall(f)
	Historico:FinishRecording(g, ok and Enum.FinishRecordingOperation.Commit or Enum.FinishRecordingOperation.Cancel)
	if not ok then error(r, 0) end
	return r
end

local function resultado(campos)
	campos.id, campos.sessao = info.id, sessao
	local ok, r = pcall(N.pedir, "/resultado", campos)
	if ok then
		local j = Http:JSONDecode(r)
		if j.cancelar then cancelou = true end
	end
end

local function ambiente(automatico)
	local erros = {}
	local amb
	amb = {
		dono = donoTipo .. donoId,
		ler = function(k)
			local v = plugin:GetSetting(prefixo .. k)
			if v == nil and memoria then v = memoria[prefixo .. k] end
			return v
		end,
		guardar = function(k, v) plugin:SetSetting(prefixo .. k, v) lembrar(prefixo .. k, v) end,
		baixar = function(h, b) return N.baixar(info.id, h, b) end,
		publicar = function(...)
			if automatico and perm.saldo <= 0 then return nil, "sem saldo liberado para publicar sozinho", "sem saldo liberado" end
			local uri, msg, parar = N.publicar(...)
			if uri then perm.saldo = math.max(0, perm.saldo - 1) end -- conta o que foi criado de verdade
			return uri, msg, parar
		end,
		carregar = function(uri, fid) return N.carregar(Content.fromUri(uri), fid) end,
		reler = N.reler, gravar = gravar,
		cancelado = function() return cancelou end,
		foco = function(tam)
			local c = workspace.CurrentCamera.CFrame
			local ponto = c.Position + c.LookVector * math.clamp(tam * 1.1, 15, 400)
			local chao = workspace:Raycast(ponto + Vector3.yAxis * 50, Vector3.yAxis * -400)
			return chao and chao.Position or ponto
		end,
		avisar = function(msg, feito, total, fim, lista, sucesso)
			ui:progresso(msg, total > 0 and feito / total or 1)
			local curtos = {}
			for i, e in lista or erros do if i <= 20 then curtos[i] = cortar(e, 200) end end
			resultado({ msg = cortar(msg, 120), feito = feito, total = total, fim = fim or false, erros = curtos, sucesso = sucesso })
		end,
	}
	return amb
end

local function opcoesDoLote()
	local e = table.clone(opc)
	if lote and lote.op and lote.op.modo == "atualizar" then
		e.soAtualizar = true
		if e.modo == "novo" then e.modo = "todas" end
		e.novos = {} -- criados no Blender agora: os únicos que uma atualização pode criar
		for _, uid in lote.op.novos or {} do e.novos[uid] = true end
	end
	if e.modo == "selecao" then e.selecao = Selecao:Get() end
	return e
end

local function replanejar()
	if not lote or ocupado then return end
	local ok, p = pcall(N.planejar, lote, ambiente(), opcoesDoLote())
	plano = ok and p or nil
	if not ok then anotar("erro", tostring(p), true) end
	pintar()
end

local function executar(automatico)
	if ocupado or not lote or not plano then return end
	ocupado, cancelou = true, false
	pintar()
	local amb = ambiente(automatico)
	local ok, r = pcall(function()
		local rv = Http:JSONDecode(N.pedir("/reivindicar", { id = info.id, sessao = sessao }))
		assert(rv.ok, "Este envio mudou ou já está sendo importado em outro Studio")
		return N.importar(lote, plano, amb, opcoesDoLote())
	end)
	local linhas, msg, certo = {}, nil, false
	if ok then
		for _, t in r.erros do table.insert(linhas, t) end
		for _, t in r.avisos do table.insert(linhas, t) end
		if r.parou == "cancelado" then msg = "Cancelado. O que já subiu fica guardado para a próxima vez"
		elseif r.parou then msg = "Parou: " .. r.parou
		else
			msg = ("%d novos, %d atualizados%s"):format(#r.novos, #r.mudados, #r.erros > 0 and (", %d com problema"):format(#r.erros) or "")
			certo = #r.erros == 0
			if certo then feitoId = info.id end
			if #r.novos > 0 and not automatico then Selecao:Set(r.novos) end
		end
	else msg = "Erro: " .. tostring(r) warn("[MeshRelay]", r) end
	anotar("importação", msg .. (linhas[1] and " · " .. linhas[1] or ""), not certo)
	amb.avisar(msg, 1, 1, true, linhas, certo)
	ocupado = false
	replanejar()
	pintar()
end

local function comando(cmd, args)
	local ok, r = pcall(N.pedir, "/comando", { cmd = cmd, args = args or {} })
	if not ok then anotar("erro", "O Blender não respondeu: " .. tostring(r), true) pintar() return nil end
	local o = Http:JSONDecode(r)
	if o.id then meus[o.id] = true end
	return o
end

-- pedidos que o Blender faz ao Studio: mandar a seleção ou listar os modelos
local function atender(p)
	local function responder(campos)
		campos.op, campos.sessao = p.op, sessao
		local ok, r = pcall(N.pedir, "/pedido", campos)
		if ok and Http:JSONDecode(r).cancelar then cancelou = true end
	end
	if not meus[p.op] and not perm.agentes then
		responder({ fim = true, sucesso = false, msg = "Agentes estão desligados no plugin (aba Automação)" })
		return
	end
	if p.cmd == "models" then
		local r = {}
		for _, m in vinculados() do table.insert(r, { nome = m.Name, caminho = m:GetFullName(), id = m:GetAttribute("BB_Id"), classe = m.ClassName }) end
		responder({ fim = true, sucesso = true, msg = #r .. " modelos", resultado = r })
		return
	end
	if p.cmd == "rig" or p.cmd == "anim" then
		local ok, r, msg = pcall(function()
			local alvo = Selecao:Get()[1]
			local nome = p.cmd == "anim" and p.args.animacao.rig or (type(p.args.models) == "table" and p.args.models[1])
			if nome and (not alvo or alvo.Name ~= nome) then
				for _, d in workspace:GetDescendants() do
					if d:IsA("Model") and d.Name == nome and #A.juntas(d) > 0 then alvo = d break end
				end
			end
			assert(alvo and alvo:IsA("Model"), "selecione o rig no Studio")
			if p.cmd == "rig" then return A.exportar(alvo), "rig " .. alvo.Name end
			local ks
			gravar("MeshRelay: animação", function() ks = A.gravar(alvo, p.args.animacao) end)
			ultimaAnim = { rig = alvo, ks = ks }
			A.tocar(alvo, ks)
			return { rig = alvo:GetFullName(), animacao = ks.Name, chaves = #ks:GetKeyframes() }, "animação " .. ks.Name .. " em AnimSaves (não publicada)"
		end)
		anotar(p.cmd == "rig" and "rig" or "animação", ok and msg or tostring(r), not ok)
		responder({ fim = true, sucesso = ok, msg = ok and msg or tostring(r):sub(1, 200), resultado = ok and r or nil })
		pintar()
		return
	end
	ocupado, cancelou = true, false
	pintar()
	local ok, erro = pcall(function()
		local alvo = Selecao:Get()
		if type(p.args.models) == "table" then
			alvo = {}
			for _, nome in p.args.models do
				for _, m in vinculados() do if m.Name == nome then table.insert(alvo, m) end end
			end
		end
		local escala = tonumber(p.args.scale) or 1
		local textos, instancias, dados = E.coletar(alvo, escala)
		E.enviar(N, p.op, sessao, textos, function() return cancelou end, function(m, f, t)
			ui:progresso(m, f / t)
			responder({ msg = m, feito = f, total = t })
		end)
		local prazo = os.clock() + 180
		while true do
			task.wait(0.5)
			local o = Http:JSONDecode(N.pedir("/op?id=" .. p.op))
			if o.estado == "ok" then
				gravar("MeshRelay: ligar ao Blender", function() E.marcar(instancias, o.resultado.marcas, donoTipo .. donoId, escala) end)
				anotar("exportação", "Enviado ao Blender: " .. table.concat(o.resultado.objetos, ", ") .. (dados.avisos[1] and " · " .. dados.avisos[1] or ""))
				return
			end
			assert(o.estado ~= "erro" and o.estado ~= "cancelado", o.msg)
			assert(os.clock() < prazo, "o Blender demorou demais para montar")
		end
	end)
	if not ok then
		anotar("erro", "Exportação: " .. tostring(erro), true)
		responder({ fim = true, sucesso = false, msg = tostring(erro):sub(1, 200) })
	end
	ocupado = false
	pintar()
end

local liveDaqui = false -- Live ligado por um clique neste painel

-- aplica o lote sozinho quando há autorização e saldo; senão mostra o que falta
local function decidir()
	if not info or not plano or not info.pode or feitoId == info.id or ocupado then return end
	info.esperando = false
	local origem = lote.op and lote.op.origem or "agente"
	local auto = origem == "auto"
	local meu = meus[info.op] or origem == "usuario" or (auto and (lote.op.por == "usuario" or liveDaqui))
	local pode = meu or perm.agentes
	-- sem clique: nunca mais assets novos do que o saldo liberado
	local gasto = plano.novos + (plano.paleta and 1 or 0)
	local function leve()
		if not (pode and auto and plano.atualizar > 0) then return end
		ocupado = true
		local ok, err = pcall(N.leve, lote, plano, ambiente(true), opcoesDoLote())
		ocupado = false
		if not ok then anotar("erro", "Aplicação leve: " .. tostring(err), true) end
		replanejar()
		pintar()
	end
	if pode and auto and gasto > 0 and gasto <= perm.saldo then
		-- edição ao vivo com geometria nova: espera assentar antes de gastar um asset
		leve()
		local este = info.id
		task.delay(8, function()
			if not (ligado and info and info.id == este and feitoId ~= este) then return end
			replanejar()
			if plano and plano.novos + (plano.paleta and 1 or 0) <= perm.saldo then executar(true) else decidir() end
		end)
	elseif pode and (gasto == 0 or gasto <= perm.saldo) then executar(auto)
	else
		leve() -- mover, escalar e recolorir não esperam pelos assets novos
		info.esperando = true
		local msg = pode and ("Pendente: %d assets novos, saldo %d"):format(gasto, perm.saldo) or ("Esperando o clique em Importar no Studio (%d assets novos)"):format(gasto)
		resultado({ msg = msg, aguardando = true })
		dizer(msg, "amarelo")
	end
end

local function chegou(e)
	local baixou, bruto = pcall(function() return table.concat(N.baixar(e.id, "lote", math.clamp(tonumber(e.blocos) or 0, 1, 200))) end)
	if not baixou then info = nil return end -- a rede falhou: a próxima volta tenta de novo
	local ok, l = pcall(function() return N.conferir(Http:JSONDecode(bruto)) end)
	info = { id = e.id, malhas = e.resumo.malhas or 0, imagens = e.resumo.imagens or 0, tris = e.resumo.tris or 0, op = e.op,
		pode = not e.feito and e.ocupado == "" and e.dirigido == true }
	lote, plano = ok and l or nil, nil
	if not ok then
		anotar("erro", tostring(l), true)
		resultado({ msg = cortar(tostring(l), 200), fim = true, recusa = true, sucesso = false })
		pintar()
		return
	end
	replanejar()
	decidir()
end

local function liberou()
	if info and info.esperando then replanejar() task.spawn(decidir) end
end

local vez = 0
local function laco()
	vez += 1
	local minha, n = vez, 0
	while ligado and minha == vez do
		if not ocupado then
			local ok, corpo = pcall(N.pedir, ("/estado?sessao=%s&jogo=%s&agentes=%d&saldo=%d&versao=%s"):format(sessao, Http:UrlEncode(jogo), perm.agentes and 1 or 0, perm.saldo, N.VERSAO))
			if not (ligado and minha == vez) then break end
			if ok then
				if not memoria then lerMemoria() end
				local okj, e = pcall(Http.JSONDecode, Http, corpo)
				if okj and type(e) == "table" and e.formato == N.FORMATO then
					conectado = true
					if e.versao == N.VERSAO then dizer("Conectado ao Blender", "verde")
					else dizer(("Conectado, mas as versões diferem (Studio %s, Blender %s): atualize os dois"):format(N.VERSAO, tostring(e.versao)), "amarelo") end
					if type(e.sinc) == "table" and (e.sinc.modo ~= sinc.modo or e.sinc.pausado ~= sinc.pausado or e.sinc.pendentes ~= sinc.pendentes) then
						sinc = e.sinc
						autoLigado = sinc.modo == "live"
						pintar()
					end
					if e.pedido then task.spawn(atender, e.pedido)
					elseif type(e.id) == "string" and e.id ~= "" and (not info or info.id ~= e.id) then
						local certo, falha = pcall(chegou, e)
						if not certo then ocupado = false anotar("erro", tostring(falha), true) pintar() end
					end
					n += 1
					if n % 3 == 1 then
						local ok2, r = pcall(N.pedir, "/ops")
						if ok2 then
							opsRemotas = Http:JSONDecode(r).ops
							table.sort(opsRemotas, function(a, b) return a.criada > b.criada end)
							if ui:aba() == "Automação" then pintar() end
						end
					end
				else dizer("Versões diferentes: atualize os dois lados", "vermelho") end
			else
				conectado = false
				local t = tostring(corpo):lower()
				if t:find("http requests are not enabled") then dizer("Ligue \"Permitir solicitações HTTP\" nas configurações do jogo", "vermelho")
				elseif t:find("connectfail") or t:find("timedout") or t:find("timeout") then dizer("Esperando o Blender", "amarelo")
				else
					if t ~= ultimoErro then ultimoErro = t; warn("MeshRelay: " .. tostring(corpo)) end
					if t:find("resposta 403") then dizer("O Blender recusou a conexão (veja meshrelay status)", "vermelho")
					else dizer("Sem acesso ao Blender: " .. tostring(corpo):sub(-90), "vermelho") end
				end
			end
		end
		task.wait(conectado and 2 or 5)
	end
end

local acoes = {
	tocar = function(ks)
		local r = rigSelecionado()
		if not r then return end
		local ok, e = pcall(A.tocar, r.inst, ks)
		if not ok then anotar("animação", tostring(e), true) pintar() end
	end,
	pararAnim = function() A.parar() end,
	ligar = function()
		if ocupado then return end
		ligado = not ligado
		conectado = false
		if ligado then dizer("Procurando o Blender…", "amarelo") task.spawn(laco) else dizer("Desligado", "cinza") end
		lugar.ligado = ligado
		guardarLugar()
		if chaveLugar then lembrar(chaveLugar, ligado) end
		pintar()
	end,
	importar = function() task.spawn(executar, false) end,
	dispensar = function() if info and not ocupado then resultado({ msg = "Dispensado no Studio", fim = true, recusa = true, sucesso = false }) feitoId, lote, plano = info.id, nil, nil pintar() end end,
	cancelar = function(id)
		if type(id) == "string" then comando("cancel", { id = id }) else cancelou = true end
	end,
	exportar = function()
		if #Selecao:Get() == 0 then anotar("erro", "Selecione algo no Studio para enviar ao Blender", true) pintar() return end
		comando("receive", { studio = sessao })
	end,
	pedirDoBlender = function() comando("send", { studio = sessao }) end,
	atualizar = function() comando("update", { studio = sessao }) end,
	pausar = function() if comando("sync", { pause = not sinc.pausado }) then sinc.pausado = not sinc.pausado end pintar() end,
	automatico = function()
		autoLigado = not autoLigado
		if not comando("sync", { on = autoLigado }) then autoLigado = false end
		liveDaqui = autoLigado
		pintar()
	end,
	agentes = function() perm.agentes = not perm.agentes pintar() liberou() end,
	saldo = function() perm.saldo = perm.saldo == 0 and 5 or perm.saldo <= 5 and 10 or perm.saldo <= 10 and 25 or perm.saldo <= 25 and 100 or 0 pintar() liberou() end, -- vale só nesta sessão
	opcao = function(chave, valor) opc[chave] = valor plugin:SetSetting("BB3_opcoes", opc) replanejar() pintar() end,
	selecionar = function(m) Selecao:Set({ m }) end,
	desfazer = function() local pode = Historico:GetCanUndo() if pode then Historico:Undo() anotar("desfazer", "Última ação do Studio desfeita") pintar() end end,
	refazer = function() local pode = Historico:GetCanRedo() if pode then Historico:Redo() anotar("refazer", "Ação refeita") pintar() end end,
}

ui = I.criar(painel, acoes)
Selecao.SelectionChanged:Connect(function()
	local a = ui:aba()
	if painel.Enabled and (a == "Rigging" or a == "Animações") then pintar() end
end)
plugin.Unloading:Connect(A.parar)
local c = {
	botao.Click:Connect(function() painel.Enabled = not painel.Enabled end),
	painel:GetPropertyChangedSignal("Enabled"):Connect(function() botao:SetActive(painel.Enabled) if painel.Enabled then pintar() end end),
	Selecao.SelectionChanged:Connect(function() if opc.modo == "selecao" then replanejar() end end),
}
plugin.Unloading:Connect(function() ligado = false cancelou = true for _, x in c do x:Disconnect() end end)
botao:SetActive(painel.Enabled)
pintar()
if lugar.ligado then acoes.ligar()
elseif lugar.ligado == nil and chaveLugar then
	-- o Studio não devolveu a preferência: pergunta ao Blender, sem registrar a sessão nem insistir
	task.spawn(function()
		while not ligado and lugar.ligado == nil do
			local ok, erro = lerMemoria()
			if ok and memoria and memoria[chaveLugar] ~= nil then
				if memoria[chaveLugar] == true and not ligado and lugar.ligado == nil then acoes.ligar() end
				break
			end
			if not ok and tostring(erro):lower():find("not enabled") then break end
			task.wait(30)
		end
	end)
end
