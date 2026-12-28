-- Painel do MeshRelay: sete seções. Só desenha o estado que recebe e chama as ações.
local I = {}
local CS = game:GetService("CollectionService")
local COR = {
	fundo = Color3.fromRGB(30, 31, 34), cartao = Color3.fromRGB(41, 43, 48), campo = Color3.fromRGB(52, 54, 60), linha = Color3.fromRGB(62, 65, 72),
	texto = Color3.fromRGB(232, 234, 238), fraco = Color3.fromRGB(154, 160, 171), azul = Color3.fromRGB(47, 111, 224), laranja = Color3.fromRGB(234, 118, 0),
	verde = Color3.fromRGB(62, 180, 108), amarelo = Color3.fromRGB(230, 174, 52), vermelho = Color3.fromRGB(214, 80, 68), cinza = Color3.fromRGB(122, 126, 134),
}

local function novo(classe, p, filhos)
	local o = Instance.new(classe)
	if o:IsA("GuiObject") then o.BorderSizePixel = 0 end
	local pai = p.Parent
	p.Parent = nil
	for k, v in p do o[k] = v end
	for _, f in filhos or {} do f.Parent = o end
	o.Parent = pai
	return o
end
local function canto(r) return novo("UICorner", { CornerRadius = UDim.new(0, r or 6) }) end
local function margem(n) local u = UDim.new(0, n) return novo("UIPadding", { PaddingLeft = u, PaddingRight = u, PaddingTop = u, PaddingBottom = u }) end
local function lista(esp, horizontal)
	return novo("UIListLayout", { Padding = UDim.new(0, esp or 6), SortOrder = Enum.SortOrder.LayoutOrder, FillDirection = horizontal and Enum.FillDirection.Horizontal or Enum.FillDirection.Vertical })
end

function I.criar(painel, acoes)
	local ui = { abaAtual = "Modelos", busca = "", filtro = 1, avancado = false, ultimo = nil }
	local raiz = novo("Frame", { Name = "Raiz", Size = UDim2.fromScale(1, 1), BackgroundColor3 = COR.fundo, Parent = painel })
	local ordem = 0
	local function texto(pai, t, tam, cor, negrito)
		ordem += 1
		return novo("TextLabel", { Text = t, TextSize = tam or 14, TextColor3 = cor or COR.texto, Font = negrito and Enum.Font.GothamMedium or Enum.Font.Gotham,
			BackgroundTransparency = 1, Size = UDim2.new(1, 0, 0, 0), AutomaticSize = Enum.AutomaticSize.Y, TextWrapped = true,
			TextXAlignment = Enum.TextXAlignment.Left, LayoutOrder = ordem, Parent = pai })
	end
	local function botao(pai, t, fundo, acao, largura, altura)
		ordem += 1
		local b = novo("TextButton", { Text = t, TextSize = 14, Font = Enum.Font.GothamMedium, TextColor3 = COR.texto, BackgroundColor3 = fundo or COR.campo,
			Size = largura or UDim2.new(1, 0, 0, altura or 32), TextTruncate = Enum.TextTruncate.AtEnd, LayoutOrder = ordem, Parent = pai }, { canto() })
		b.Activated:Connect(acao)
		return b
	end
	local function cartao(pai, horizontal)
		ordem += 1
		return novo("Frame", { BackgroundColor3 = COR.cartao, Size = UDim2.new(1, 0, 0, 0), AutomaticSize = Enum.AutomaticSize.Y, LayoutOrder = ordem, Parent = pai },
			{ canto(8), margem(10), lista(6, horizontal) })
	end
	local function barraDe(pai, fracao)
		ordem += 1
		local f = novo("Frame", { BackgroundColor3 = COR.linha, Size = UDim2.new(1, 0, 0, 6), LayoutOrder = ordem, Parent = pai }, { canto(3) })
		return novo("Frame", { Name = "Cheia", BackgroundColor3 = COR.azul, Size = UDim2.fromScale(math.clamp(fracao, 0, 1), 1), Parent = f }, { canto(3) })
	end
	local function interruptor(pai, rotulo, ligado, acao)
		local b = botao(pai, rotulo, COR.campo, acao, nil, 34)
		b.TextXAlignment = Enum.TextXAlignment.Left
		margem(10).Parent = b
		local t = novo("Frame", { AnchorPoint = Vector2.new(1, .5), Position = UDim2.fromScale(1, .5), Size = UDim2.fromOffset(34, 18), BackgroundColor3 = ligado and COR.verde or COR.linha, Parent = b }, { canto(9) })
		novo("Frame", { Position = UDim2.fromOffset(ligado and 18 or 2, 2), Size = UDim2.fromOffset(14, 14), BackgroundColor3 = COR.texto, Parent = t }, { canto(7) })
	end

	-- cabeçalho: marca, estado e botão de ligar
	local topo = novo("Frame", { BackgroundTransparency = 1, Size = UDim2.new(1, -20, 0, 44), Position = UDim2.fromOffset(10, 6), Parent = raiz })
	novo("Frame", { BackgroundColor3 = COR.laranja, Size = UDim2.fromOffset(4, 30), Position = UDim2.fromOffset(0, 7), Parent = topo }, { canto(2) })
	texto(topo, "MeshRelay", 16, COR.texto, true).Position = UDim2.fromOffset(12, 5)
	local luz = novo("Frame", { Size = UDim2.fromOffset(8, 8), Position = UDim2.fromOffset(12, 30), Parent = topo }, { canto(4) })
	local estado = texto(topo, "", 12, COR.fraco)
	estado.Position, estado.Size, estado.AutomaticSize, estado.TextTruncate, estado.TextWrapped = UDim2.fromOffset(25, 26), UDim2.new(1, -125, 0, 16), Enum.AutomaticSize.None, Enum.TextTruncate.AtEnd, false
	local corpo = novo("ScrollingFrame", { Position = UDim2.fromOffset(0, 56), Size = UDim2.new(1, 0, 1, -56), BackgroundTransparency = 1, CanvasSize = UDim2.new(),
		AutomaticCanvasSize = Enum.AutomaticSize.Y, ScrollBarThickness = 6, ScrollingDirection = Enum.ScrollingDirection.Y, Parent = raiz }, { margem(10), lista(8) })
	local SECOES = { { "Modelos", "◆" }, { "Materiais", "◑" }, { "Rigging", "⌇" }, { "Animações", "▶" }, { "Sincronização", "↔" }, { "Automação", "⚙" }, { "Histórico", "≡" } }

	local progTexto, progBarra

	-- miniatura 3D do modelo (só para poucas linhas visíveis)
	local function miniatura(pai, m, com3d)
		local v = novo("ViewportFrame", { BackgroundColor3 = COR.campo, Size = UDim2.fromOffset(46, 46), Ambient = Color3.fromRGB(150, 150, 150), LayoutOrder = 0, Parent = pai }, { canto(6) })
		if not com3d then return end
		local ok, copia = pcall(function()
			local c = Instance.new("Model")
			local q = 0
			local lista_ = m:IsA("BasePart") and { m, table.unpack(m:GetDescendants()) } or m:GetDescendants()
			for _, d in lista_ do
				if d:IsA("BasePart") and q < 60 then
					q += 1
					local p = d:Clone()
					for _, f in p:GetChildren() do if not f:IsA("SurfaceAppearance") and not f:IsA("DataModelMesh") then f:Destroy() end end
					-- a cópia da miniatura não pode contar como modelo vinculado
					CS:RemoveTag(p, "BlenderBridge")
					for nome in p:GetAttributes() do p:SetAttribute(nome, nil) end
					p.Parent = c
				end
			end
			return c
		end)
		if not ok or not copia:FindFirstChildWhichIsA("BasePart") then return end
		copia.Parent = v
		local cf, tam = copia:GetBoundingBox()
		local cam = novo("Camera", { FieldOfView = 30, Parent = v })
		cam.CFrame = CFrame.lookAt(cf.Position + Vector3.new(1, .7, 1).Unit * math.max(tam.Magnitude * 1.8, 2), cf.Position)
		v.CurrentCamera = cam
	end

	local function escolher(pai, s, rotulo, chave, itens)
		local atual, prox = "", itens[1][1]
		for k, i in itens do if i[1] == s.opc[chave] then atual, prox = i[2], itens[k % #itens + 1][1] end end
		botao(pai, rotulo .. ": " .. atual, COR.campo, function() acoes.opcao(chave, prox) end, nil, 28)
	end

	local function topoFixo(s)
		botao(corpo, s.ligado and "Desconectar" or "Conectar", s.ligado and COR.campo or COR.verde, acoes.ligar, nil, 36)
		ordem += 1
		local par = novo("Frame", { BackgroundTransparency = 1, Size = UDim2.new(1, 0, 0, 40), LayoutOrder = ordem, Parent = corpo }, { lista(6, true) })
		botao(par, "Enviar ao Blender", s.conectado and COR.laranja or COR.campo, acoes.exportar, UDim2.new(.5, -3, 1, 0))
		botao(par, "Receber do Blender", COR.campo, acoes.pedirDoBlender, UDim2.new(.5, -3, 1, 0))
		interruptor(corpo, "Live Sync", s.auto, acoes.automatico)
		if s.sinc.modo ~= "manual" then
			botao(corpo, (s.sinc.pausado and "Retomar sincronização" or "Pausar sincronização") .. (s.sinc.pendentes > 0 and (" · %d pendente(s)"):format(s.sinc.pendentes) or ""), COR.campo, acoes.pausar, nil, 28)
		end
		botao(corpo, "Atualizar modelos vinculados", COR.campo, acoes.atualizar)
		if s.lote then
			local c = cartao(corpo)
			texto(c, ("Chegou do Blender: %d modelo%s"):format(#s.lote.nos, #s.lote.nos == 1 and "" or "s"), 15, COR.laranja, true)
			local nomes = {}
			for i, n in s.lote.nos do if i <= 6 then nomes[i] = "• " .. n.nome end end
			if #s.lote.nos > 6 then nomes[7] = ("… e mais %d"):format(#s.lote.nos - 6) end
			texto(c, table.concat(nomes, "\n"), 13)
			local p = s.plano
			if p then
				texto(c, ("%d malhas · %d texturas · %d triângulos"):format(s.info.malhas, s.info.imagens, s.info.tris), 12, COR.fraco)
				texto(c, p.novos == 0 and "Nenhum asset novo: tudo já está na conta." or
					("Vai criar %d assets na sua conta%s."):format(p.novos, s.dono == "Group" and " de grupo" or ""), 13, p.novos > 0 and COR.amarelo or COR.verde)
				if s.aviso and p.novos > 0 then texto(c, s.aviso, 12, COR.amarelo) end
				if s.feito then texto(c, "Já importado.", 13, COR.verde) end
				if not s.ocupado then
					botao(c, p.novos > 0 and ("Criar %d assets e importar"):format(p.novos) or (p.atualizar > 0 and "Atualizar" or "Importar"), COR.azul, acoes.importar, nil, 36)
					botao(c, "Dispensar", COR.campo, acoes.dispensar)
				end
			end
		end
		if s.ocupado then
			local c = cartao(corpo)
			progTexto = texto(c, "Transferindo…", 13)
			progBarra = barraDe(c, 0)
			botao(c, "Cancelar", COR.vermelho, function() acoes.cancelar() end)
		end
	end

	local function abaModelos(s)
		texto(corpo, "Clique num modelo para selecioná-lo no Studio.", 12, COR.fraco)
		ordem += 1
		local busca = novo("TextBox", { PlaceholderText = "Buscar modelo…", Text = ui.busca, TextSize = 13, Font = Enum.Font.Gotham, TextColor3 = COR.texto, PlaceholderColor3 = COR.fraco,
			BackgroundColor3 = COR.campo, ClearTextOnFocus = false, TextXAlignment = Enum.TextXAlignment.Left, Size = UDim2.new(1, 0, 0, 28), LayoutOrder = ordem, Parent = corpo }, { canto(), margem(6) })
		busca.FocusLost:Connect(function() if busca.Text ~= ui.busca then ui.busca = busca.Text ui:desenhar(ui.ultimo) end end)
		local filtros = { "Todos", "Do Blender", "Do Studio" }
		botao(corpo, "Filtro: " .. filtros[ui.filtro], COR.campo, function() ui.filtro = ui.filtro % 3 + 1 ui:desenhar(ui.ultimo) end, nil, 28)

		local q = 0
		for _, m in s.modelos do
			local origem = m:GetAttribute("BB_Origem") or "blender"
			if ui.busca ~= "" and not m.Name:lower():find(ui.busca:lower(), 1, true) then continue end
			if (ui.filtro == 2 and origem ~= "blender") or (ui.filtro == 3 and origem ~= "studio") then continue end
			q += 1
			if q > 60 then texto(corpo, "Use a busca para ver os outros.", 12, COR.fraco) break end
			local pecas, texturas, filhos = m:IsA("BasePart") and 1 or 0, 0, {}
			for _, d in m:GetDescendants() do
				if d:IsA("BasePart") then pecas += 1 elseif d:IsA("SurfaceAppearance") then texturas += 1 end
				if d.Parent == m and d:GetAttribute("BB_Id") then table.insert(filhos, d.Name) end
			end
			ordem += 1
			local b = novo("TextButton", { Text = "", BackgroundColor3 = COR.cartao, Size = UDim2.new(1, 0, 0, 62), LayoutOrder = ordem, Parent = corpo }, { canto(8), margem(8) })
			b.Activated:Connect(function() acoes.selecionar(m) end)
			miniatura(b, m, q <= 8)
			local n = texto(b, m.Name, 14, COR.texto, true)
			n.Position, n.Size, n.AutomaticSize, n.TextTruncate, n.TextWrapped = UDim2.fromOffset(56, 2), UDim2.new(1, -56, 0, 18), Enum.AutomaticSize.None, Enum.TextTruncate.AtEnd, false
			local d = texto(b, ("%d peças · %d com textura\n%s%s"):format(pecas, texturas, origem == "studio" and "veio do Studio" or "veio do Blender",
				#filhos > 0 and " · " .. table.concat(filhos, ", ") or ""), 11, COR.fraco)
			d.Position, d.Size, d.AutomaticSize, d.TextTruncate = UDim2.fromOffset(56, 21), UDim2.new(1, -56, 0, 28), Enum.AutomaticSize.None, Enum.TextTruncate.AtEnd
		end
		if q == 0 then texto(corpo, #s.modelos == 0 and "Nenhum modelo vinculado ainda. Envie um do Blender (tecla N) ou daqui." or "Nada com esse filtro.", 13, COR.fraco) end

		botao(corpo, ui.avancado and "Ocultar avançado" or "Avançado…", COR.fundo, function() ui.avancado = not ui.avancado ui:desenhar(ui.ultimo) end, nil, 26)
		if ui.avancado then
			local c = cartao(corpo)
			escolher(c, s, "Colocar", "pertoDaCamera", { { true, "perto da câmera" }, { false, "posição do Blender" } })
			escolher(c, s, "Colisão", "colisao", { { "simples", "simples" }, { "precisa", "precisa" }, { "nenhuma", "nenhuma" } })
			escolher(c, s, "Ancorado", "ancorado", { { true, "sim" }, { false, "não" } })
		end
	end

	local ESTADOS = { fila = COR.amarelo, aguardando = COR.amarelo, montar = COR.azul, studio = COR.azul, ok = COR.verde, erro = COR.vermelho, cancelado = COR.cinza }
	local function abaAutomacao(s)
		interruptor(corpo, "Agentes podem operar", s.perm.agentes, acoes.agentes)
		texto(corpo, "Permite que Claude, Codex ou scripts, pelo comando meshrelay, usem este Studio sem clique.", 12, COR.fraco)
		botao(corpo, "Assets novos sem perguntar: " .. s.perm.saldo, COR.campo, acoes.saldo)
		texto(corpo, "Saldo desta sessão (0, 10, 25 ou 100). Acima dele, pede o clique. Publicar usa a sua conta.", 12, COR.fraco)
		texto(corpo, "Operações", 14, COR.texto, true)
		for i, o in s.ops do
			if i > 8 then break end
			local c = cartao(corpo)
			texto(c, ("%s · %s · %s"):format(o.cmd, o.estado, o.origem == "usuario" and "você" or "painel ou agente"), 13, ESTADOS[o.estado], true)
			if o.msg ~= "" then texto(c, o.msg, 12, COR.fraco) end
			if o.total > 0 and o.estado == "studio" then barraDe(c, o.feito / o.total) end
			if o.estado ~= "ok" and o.estado ~= "erro" and o.estado ~= "cancelado" then botao(c, "Cancelar", COR.campo, function() acoes.cancelar(o.id) end, nil, 26) end
		end
		if #s.ops == 0 then texto(corpo, "Nenhuma operação desde que o Blender abriu.", 13, COR.fraco) end
	end

	local function abaHistorico(s)
		ordem += 1
		local f = novo("Frame", { BackgroundTransparency = 1, Size = UDim2.new(1, 0, 0, 32), LayoutOrder = ordem, Parent = corpo }, { lista(6, true) })
		botao(f, "Desfazer", COR.campo, acoes.desfazer, UDim2.new(.5, -3, 1, 0))
		botao(f, "Refazer", COR.campo, acoes.refazer, UDim2.new(.5, -3, 1, 0))
		for _, h in s.historico do
			local c = cartao(corpo)
			texto(c, ("%s · %s"):format(h.t, os.date("%d/%m %H:%M", h.q)), 12, h.e and COR.vermelho or COR.verde, true)
			texto(c, h.m, 13)
		end
		if #s.historico == 0 then texto(corpo, "Importações, exportações e erros aparecem aqui.", 13, COR.fraco) end
	end

	local function abaMateriais(s)
		escolher(corpo, s, "Importar", "materiais", { { true, "com texturas" }, { false, "só cor lisa" } })
		texto(corpo, "Material procedural vira imagem no Blender: aba Materiais, resolução 256, 512 ou 1024.", 12, COR.fraco)
		local q = 0
		for _, m in s.modelos do
			local nomes, n = {}, 0
			for _, d in m:GetDescendants() do
				if d:IsA("SurfaceAppearance") then
					n += 1
					for _, par in { { "ColorMapContent", "cor" }, { "NormalMapContent", "normal" }, { "RoughnessMapContent", "rugosidade" }, { "MetalnessMapContent", "metal" } } do
						local ok, v = pcall(function() return d[par[1]] end)
						if ok and v.SourceType ~= Enum.ContentSourceType.None then nomes[par[2]] = true end
					end
				end
			end
			if n > 0 and q < 30 then
				q += 1
				local mapas = {}
				for nome in nomes do table.insert(mapas, nome) end
				table.sort(mapas)
				botao(corpo, ("%s · %d com textura (%s)"):format(m.Name, n, table.concat(mapas, ", ")), COR.cartao, function() acoes.selecionar(m) end)
			end
		end
		if q == 0 then texto(corpo, "Nenhum modelo vinculado tem textura.", 13, COR.fraco) end
	end

	local function semRig()
		texto(corpo, "Selecione um personagem ou modelo com Motor6D ou AnimationConstraint.", 13, COR.fraco)
	end

	local function abaRigging(s)
		if not s.rig then return semRig() end
		local c = cartao(corpo)
		texto(c, s.rig.nome, 14, COR.texto, true)
		texto(c, ("%d juntas · %d animações em AnimSaves"):format(s.rig.juntas, #s.rig.animacoes), 12, COR.fraco)
		texto(c, "Para levar este rig ao Blender: aba Rigging > Trazer rig do Studio (ou meshrelay rig).", 12, COR.fraco)
		texto(corpo, "Vai como armadura e caixas de referência. Malha com skin (ossos dentro da malha) ainda não é transferida.", 12, COR.fraco)
	end

	local function abaAnimacoes(s)
		if not s.rig then return semRig() end
		texto(corpo, s.rig.nome, 14, COR.texto, true)
		for _, ks in s.rig.animacoes do
			botao(corpo, "Prévia: " .. ks.Name .. (ks.Loop and " (loop)" or ""), COR.campo, function() acoes.tocar(ks) end)
		end
		if #s.rig.animacoes == 0 then texto(corpo, "Nenhuma animação em AnimSaves. No Blender: Animações > Enviar animação ativa.", 13, COR.fraco)
		else botao(corpo, "Parar prévia", COR.cartao, acoes.pararAnim) end
		texto(corpo, "A prévia não publica nada. Para usar no jogo, publique pela ferramenta de animação do Studio.", 12, COR.fraco)
	end

	local function abaSinc(s)
		texto(corpo, ({ manual = "Modo manual: nada é enviado sozinho.", salvar = "Modo Ao salvar: envia quando o .blend é salvo.", live = "Live Sync: envia pouco depois de cada mudança." })[s.sinc.modo] or "", 13)
		texto(corpo, "Blender para Studio, só o que mudou. Geometria editada vai ao sair do Modo Edição.", 12, COR.fraco)
		escolher(corpo, s, "Se já existe", "modo", { { "todas", "atualizar cópias" }, { "selecao", "só selecionadas" }, { "novo", "importar como novo" } })
		escolher(corpo, s, "Posição do modelo", "posicaoBlender", { { false, "vale o Studio" }, { true, "vale o Blender" } })
		escolher(corpo, s, "Apagado no Blender", "apagar", { { false, "mantém" }, { true, "apaga" } })
		texto(corpo, "Studio para Blender é manual: Enviar seleção para o Blender.", 12, COR.fraco)
	end

	function ui:aba() return self.abaAtual end
	function ui:progresso(msg, fracao)
		if progTexto and progTexto.Parent then progTexto.Text = msg progBarra.Size = UDim2.fromScale(math.clamp(fracao, 0, 1), 1) end
	end
	function ui:desenhar(s)
		if not s then return end
		self.ultimo = s
		estado.Text, luz.BackgroundColor3 = s.estado, COR[s.tom]
		for _, f in corpo:GetChildren() do if f:IsA("GuiObject") then f:Destroy() end end
		ordem = 10
		topoFixo(s)
		local abas = { Modelos = abaModelos, Materiais = abaMateriais, Rigging = abaRigging, ["Animações"] = abaAnimacoes, ["Sincronização"] = abaSinc,
			["Automação"] = abaAutomacao, ["Histórico"] = abaHistorico }
		for _, sec in SECOES do
			local nome, aberta = sec[1], self.abaAtual == sec[1]
			local h = botao(corpo, ("%s  %s  %s"):format(sec[2], nome, aberta and "–" or "+"), aberta and COR.campo or COR.cartao,
				function() ui.abaAtual = aberta and "" or nome ui:desenhar(ui.ultimo) end, nil, 30)
			h.TextXAlignment = Enum.TextXAlignment.Left
			margem(8).Parent = h
			if aberta then abas[nome](s) end
		end
	end
	return ui
end

return I
