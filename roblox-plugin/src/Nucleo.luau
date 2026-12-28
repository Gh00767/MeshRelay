-- Núcleo do MeshRelay (protocolo 2): baixa, publica, monta e atualiza modelos. Não conhece nenhum jogo.
-- Rede, publicação e memória são injetadas (amb), para dar para testar sem publicar nada.
local AS = game:GetService("AssetService")
local Http = game:GetService("HttpService")
local CS = game:GetService("CollectionService")
local Codigo = game:GetService("EncodingService")
local N = { FORMATO = 2, VERSAO = "4.0.1",
	URL = "http://localhost:47811", TAG = "BlenderBridge" }
local PADRAO = Color3.fromRGB(163, 162, 165)
N.COLISAO = { nenhuma = "Hull", simples = "Hull", precisa = "PreciseConvexDecomposition" }

-- ---------- rede ----------
function N.pedir(rota, corpo)
	local r = Http:RequestAsync({
		Url = N.URL .. rota, Method = corpo and "POST" or "GET",
		Headers = { ["X-Blender-Bridge"] = "2", ["X-MeshRelay"] = "2", ["Content-Type"] = "application/json" },
		Body = corpo and Http:JSONEncode(corpo) or nil,
	})
	if not r.Success then error("resposta " .. r.StatusCode, 0) end
	return r.Body
end

function N.baixar(id, h, blocos)
	local t = {}
	for i = 1, blocos do t[i] = N.pedir(("/bloco?id=%s&h=%s&i=%d"):format(id, h, i)) end
	return t
end

-- ---------- conferência do que chega ----------
local function num(v, max) return type(v) == "number" and v == v and math.abs(v) <= (max or 1e6) end
local function lista(t, n, max)
	if type(t) ~= "table" or #t ~= n then return false end
	for _, v in t do if not num(v, max) then return false end end
	return true
end
local function hashOk(h, letra) return type(h) == "string" and #h == 41 and h:sub(1, 1) == letra and not h:sub(2):find("[^0-9a-f]") end

function N.conferir(l)
	assert(type(l) == "table" and l.formato == N.FORMATO, "Versões diferentes: atualize o complemento do Blender e o plugin do Studio")
	assert(type(l.nos) == "table" and type(l.malhas) == "table" and type(l.imagens) == "table" and type(l.materiais) == "table" and type(l.presentes) == "table", "envio incompleto")
	local q = 0
	local function no(n, fundo)
		q += 1
		assert(q <= 20000 and fundo < 60, "envio grande demais")
		assert(type(n.uid) == "string" and #n.uid == 32 and type(n.nome) == "string" and #n.nome <= 400 and lista(n.cf, 12), "modelo inválido no envio")
		for _, p in n.pecas do
			assert(type(p.chave) == "string" and #p.chave < 40 and l.malhas[p.malha] and hashOk(p.malha, "m") and l.materiais[p.mat] and lista(p.centro, 3) and lista(p.tam, 3), "peça inválida em " .. n.nome)
		end
		for _, f in n.filhos do no(f, fundo + 1) end
	end
	for _, n in l.nos do no(n, 1) end
	for h, i in l.malhas do assert(hashOk(h, "m") and num(i.blocos, 60), "malha inválida") end
	for h, i in l.imagens do assert(hashOk(h, "i") and num(i.blocos, 60) and num(i.w, 1024) and num(i.h, 1024) and i.w >= 1 and i.h >= 1, "imagem inválida") end
	for _, m in l.materiais do
		assert(lista(m.cor, 3, 255), "material inválido")
		for _, h in m.mapas or {} do assert(l.imagens[h], "textura faltando no envio") end
	end
	return l
end

-- ---------- malha e imagem ----------
-- paleta universal: 32 tons por canal, um bloco 4x4 por cor (só entra em uso se a cor da face não sobreviver ao envio)
local function celula(c)
	return math.round(c[1] / 255 * 31) * 1024 + math.round(c[2] / 255 * 31) * 32 + math.round(c[3] / 255 * 31)
end
function N.paleta()
	local im = AS:CreateEditableImage({ Size = Vector2.new(1024, 512) })
	local b = buffer.create(1024 * 512 * 4)
	for y = 0, 511 do
		for x = 0, 1023 do
			local i = (y // 4) * 256 + x // 4
			local r, g, bl = i // 1024, i // 32 % 32, i % 32
			-- 163/162/165 = cor padrão da peça: ela multiplica a cor da face, mas não a textura
			buffer.writeu32(b, (y * 1024 + x) * 4, bit32.bor(math.round(r / 31 * 163), bit32.lshift(math.round(g / 31 * 162), 8), bit32.lshift(math.round(bl / 31 * 165), 16), 0xFF000000))
		end
		if y % 64 == 0 then task.wait() end
	end
	im:WritePixelsBuffer(Vector2.zero, Vector2.new(1024, 512), b)
	return im
end

function N.malha(d)
	assert(type(d) == "table" and d.formato == N.FORMATO, "malha de outra versão")
	local tris = #d.f // 3
	assert(tris > 0 and tris <= 20000 and #d.f == tris * 3 and #d.fn == tris * 3 and #d.v % 3 == 0 and #d.n % 3 == 0, "dados de malha inválidos")
	local function vetores(t)
		local r = table.create(#t // 3)
		for i = 1, #t, 3 do
			assert(num(t[i]) and num(t[i + 1]) and num(t[i + 2]), "número inválido na malha")
			r[#r + 1] = Vector3.new(t[i], t[i + 1], t[i + 2])
		end
		return r
	end
	local m = AS:CreateEditableMesh()
	local v, n, cores, uvs = vetores(d.v), {}, {}, {}
	for i, q in vetores(d.n) do n[i] = m:AddNormal(q) end
	for i, q in d.c or {} do
		cores[i] = m:AddColor(Color3.fromRGB(q[1], q[2], q[3]), 1)
		local e = celula(q)
		uvs[i] = m:AddUV(Vector2.new((e % 256 + 0.5) / 256, (e // 256 + 0.5) / 128))
	end
	if d.u then
		for i = 1, #d.u, 2 do
			assert(num(d.u[i]) and num(d.u[i + 1]), "UV inválida")
			uvs[#uvs + 1] = m:AddUV(Vector2.new(d.u[i], d.u[i + 1]))
		end
	end
	for t = 0, tris - 1 do
		local a, b, c = t * 3 + 1, t * 3 + 2, t * 3 + 3
		local face = m:AddTriangle(m:AddVertex(v[d.f[a] + 1]), m:AddVertex(v[d.f[b] + 1]), m:AddVertex(v[d.f[c] + 1]))
		m:SetFaceNormals(face, { n[d.fn[a] + 1], n[d.fn[b] + 1], n[d.fn[c] + 1] })
		if d.fu then m:SetFaceUVs(face, { uvs[d.fu[a] + 1], uvs[d.fu[b] + 1], uvs[d.fu[c] + 1] }) end
		if d.fc then
			local i = d.fc[t + 1] + 1
			m:SetFaceColors(face, { cores[i], cores[i], cores[i] })
			m:SetFaceUVs(face, { uvs[i], uvs[i], uvs[i] })
		end
		if t % 3000 == 2999 then task.wait() end
	end
	return m
end

function N.imagem(blocos, w, h)
	local px, pos = buffer.create(w * h * 4), 0
	for _, t in blocos do
		local b = Codigo:Base64Decode(buffer.fromstring(t))
		assert(pos + buffer.len(b) <= buffer.len(px), "imagem com tamanho errado")
		buffer.copy(px, pos, b)
		pos += buffer.len(b)
	end
	assert(pos == buffer.len(px), "imagem incompleta")
	local im = AS:CreateEditableImage({ Size = Vector2.new(w, h) })
	im:WritePixelsBuffer(Vector2.zero, Vector2.new(w, h), px)
	return im
end

function N.coresVivas(m)
	local vistas, q = {}, 0
	for _, face in m:GetFaces() do
		for _, id in m:GetFaceColors(face) do
			local c = m:GetColor(id)
			local k = c and c:ToHex() or "nada"
			if not vistas[k] then vistas[k] = true q += 1 end
		end
		if q > 1 then return true end
	end
	return false
end

-- ---------- conta e publicação (de verdade) ----------
-- quem vai ser o dono dos assets: o grupo do jogo ou a pessoa logada
function N.dono()
	if game.CreatorType == Enum.CreatorType.Group and game.CreatorId > 0 then return "Group", game.CreatorId, nil end
	local id = game:GetService("StudioService"):GetUserId()
	local aviso = game.CreatorId > 0 and game.CreatorId ~= id and "Este jogo é de outra conta: os assets ficam na SUA conta e podem não abrir aqui." or nil
	return "User", id, aviso
end

-- devolve uri | nil, mensagem, parar
function N.publicar(objeto, tipo, nome)
	local dt, di = N.dono()
	local op = { Name = nome:sub(1, 50), Description = "MeshRelay", CreatorId = di, CreatorType = Enum.AssetCreatorType[dt] }
	for tentativa = 1, 6 do
		local ok, r = pcall(function() return AS:CreatePlatformContentAsync(objeto, tipo, op) end)
		if ok then return r.Uri end
		if type(r) ~= "table" then
			-- Studio sem o método novo liberado: usa o anterior
			if not tostring(r):lower():find("not available") and not tostring(r):lower():find("not enabled") then return nil, tostring(r), true end
			local ok2, res, id = pcall(function() return AS:CreateAssetAsync(objeto, tipo, op) end)
			if ok2 and res == Enum.CreateAssetResult.Success then return "rbxassetid://" .. id end
			return nil, "o Studio recusou o envio: " .. tostring(ok2 and id or res), true
		end
		if r.Code == "NotAllowed" then
			return nil, "Falta 1 passo: em Arquivo > Configurações do Studio, procure por \"Allow Local Plugins To Create Assets\", ligue e importe de novo", true
		elseif r.Code == "RateLimited" then
			task.wait(math.clamp(r.RetryAfter or 20, 1, 90) + 1)
		elseif r.Code == "UploadFailed" and r.Retryable then
			task.wait(2 ^ tentativa)
		elseif r.Code == "PermissionDenied" or r.Code == "UnsupportedContext" then
			return nil, r.Code .. ": " .. tostring(r.Message), true
		else
			return nil, r.Code .. ": " .. tostring(r.Message)
		end
	end
	return nil, "o Roblox não aceitou depois de várias tentativas"
end

function N.carregar(conteudo, fidelidade)
	local erro
	for i = 1, 6 do
		local ok, mp = pcall(function() return AS:CreateMeshPartAsync(conteudo, { CollisionFidelity = Enum.CollisionFidelity[fidelidade] }) end)
		if ok then return mp end
		erro = mp
		task.wait(i)
	end
	error("não carregou: " .. tostring(erro), 0)
end

function N.reler(uri)
	for i = 1, 5 do
		local ok, m = pcall(function() return AS:CreateEditableMeshAsync(Content.fromUri(uri)) end)
		if ok and m then return m end
		task.wait(i)
	end
end

-- ---------- instâncias já importadas ----------
-- um nó é um Model ou, para peças que vieram do Studio, a própria peça
-- Folder e Accessory que foram ao Blender também são nós: sem posição própria, usam a do pai
local function semQuadro(i) return i:IsA("Folder") or i:IsA("Accessory") end
local function ehModelo(i) return (i:IsA("Model") or i:IsA("BasePart") or semQuadro(i)) and i:GetAttribute("BB_Id") ~= nil end
local function minhasPecas(no)
	local r = {}
	if no:IsA("BasePart") then
		local k = no:GetAttribute("BB_Chave")
		if k then r[k] = { no } end
		return r
	end
	for _, p in no:GetChildren() do
		if p:IsA("BasePart") and p:GetAttribute("BB_Chave") and not p:GetAttribute("BB_Id") then
			local k = p:GetAttribute("BB_Chave")
			r[k] = r[k] or {}
			table.insert(r[k], p)
		end
	end
	return r
end
N.pecas = minhasPecas
local function escalaDe(i)
	while i and not i:IsA("Model") do i = i.Parent end
	return (i and i ~= workspace) and i:GetScale() or 1
end
local function quadro(i, escala)
	if i:IsA("Model") then return i:GetPivot() end
	if semQuadro(i) then return i.Parent and i.Parent ~= workspace and quadro(i.Parent, escala) or CFrame.identity end
	return i.CFrame * CFrame.new(-(i:GetAttribute("BB_Centro") or Vector3.zero) * escala)
end
local function mover(i, alvo, escala)
	if semQuadro(i) then return end
	if i:IsA("Model") then i:PivotTo(alvo) return end
	local antes = i.CFrame
	i.CFrame = alvo * CFrame.new((i:GetAttribute("BB_Centro") or Vector3.zero) * escala)
	for _, d in i:GetDescendants() do
		if d:IsA("BasePart") then d.CFrame = i.CFrame * antes:ToObjectSpace(d.CFrame) end
	end
end
local function fidDe(p, colisao) return p:IsA("MeshPart") and p.CollisionFidelity.Name or N.COLISAO[colisao] or "Hull" end
local function texturizado(lote, p, opc) return opc.materiais and next(lote.materiais[p.mat].mapas or {}) ~= nil end

function N.instancias(uid)
	local r = {}
	for _, i in CS:GetTagged(N.TAG) do if ehModelo(i) and i:GetAttribute("BB_Id") == uid then table.insert(r, i) end end
	return r
end

local function contemDoUsuario(modelo)
	for _, d in modelo:GetDescendants() do
		local meu = d:GetAttribute("BB_Id") or d:GetAttribute("BB_Chave") or d:GetAttribute("BB_Sup")
		if not meu then return true end
	end
	return false
end

-- modelos de "todos" que têm a ver com a seleção do Studio
local function filtrar(todos, sel)
	local r = {}
	for _, m in todos do
		for _, s in sel do
			if s == m or s:IsDescendantOf(m) or m:IsDescendantOf(s) then table.insert(r, m) break end
		end
	end
	return r
end

-- ---------- plano: o que vai mudar e quantos assets NOVOS serão criados (não baixa nem publica) ----------
function N.planejar(lote, amb, opc)
	local plano = { raizes = {}, malhas = {}, imagens = {}, novosM = 0, novosI = 0, reusados = 0, criar = 0, atualizar = 0 }
	-- URIs que já estão no jogo valem como memória, se forem do mesmo dono
	local noJogo = {}
	for _, i in CS:GetTagged(N.TAG) do
		if i:GetAttribute("BB_Dono") == amb.dono then
			for _, ps in minhasPecas(i) do
				for _, p in ps do
					if p:IsA("MeshPart") and p.MeshId ~= "" then noJogo[p:GetAttribute("BB_Malha") or ""] = p.MeshId end
				end
			end
		end
	end
	function plano.uri(h) return amb.ler(h) or noJogo[h] end
	local function querer(tab, h, nome)
		if tab[h] then return tab[h] end
		tab[h] = { nome = nome, uri = plano.uri(h), fids = {} }
		return tab[h]
	end
	local function material(p, nome)
		if not opc.materiais then return end
		for k, h in lote.materiais[p.mat].mapas or {} do querer(plano.imagens, h, nome .. " " .. k) end
	end
	local function novo(n)
		for _, p in n.pecas do
			querer(plano.malhas, p.malha, n.nome).fids[N.COLISAO[n.colisao or opc.colisao] or "Hull"] = true
			material(p, n.nome)
		end
		for _, f in n.filhos do novo(f) end
	end
	local function velho(n, porUid)
		local alvos = porUid[n.uid]
		if not alvos then return novo(n) end
		for _, m in alvos do
			local tem = minhasPecas(m)
			for _, p in n.pecas do
				for _, inst in tem[p.chave] or {} do
					local converter = not inst:IsA("MeshPart") and inst:GetAttribute("BB_Mat") ~= p.mat and texturizado(lote, p, opc)
					if not p.fixa and (inst:GetAttribute("BB_Malha") ~= p.malha or converter) then querer(plano.malhas, p.malha, n.nome).fids[fidDe(inst, n.colisao or opc.colisao)] = true end
					if inst:GetAttribute("BB_Mat") ~= p.mat then material(p, n.nome) end
				end
				if not tem[p.chave] then
					querer(plano.malhas, p.malha, n.nome).fids[N.COLISAO[n.colisao or opc.colisao] or "Hull"] = true
					material(p, n.nome)
				end
			end
		end
		for _, f in n.filhos do velho(f, porUid) end
	end
	for _, n in lote.nos do
		local alvos = {}
		if opc.modo ~= "novo" then alvos = N.instancias(n.uid) end
		if opc.modo == "selecao" then alvos = filtrar(alvos, opc.selecao or {}) end
		local r = { no = n, alvos = {} }
		for _, a in alvos do
			local ind = { [n.uid] = { a } }
			for _, d in a:GetDescendants() do
				if ehModelo(d) then
					local u = d:GetAttribute("BB_Id")
					ind[u] = ind[u] or {}
					table.insert(ind[u], d)
				end
			end
			table.insert(r.alvos, { raiz = a, ind = ind })
			velho(n, ind)
			plano.atualizar += 1
		end
		if #alvos == 0 then
			if opc.modo == "selecao" or (opc.soAtualizar and not (opc.novos and opc.novos[n.uid])) then r.pular = true else novo(n) plano.criar += 1 end
		end
		table.insert(plano.raizes, r)
	end
	local coloridas = false
	for h, m in plano.malhas do
		if m.uri then plano.reusados += 1 else plano.novosM += 1 end
		if lote.malhas[h].cores > 0 then coloridas = true end
	end
	for _, i in plano.imagens do if i.uri then plano.reusados += 1 else plano.novosI += 1 end end
	plano.paleta = coloridas and amb.ler("corViva") ~= true and not amb.ler("paleta")
	plano.novos = plano.novosM + plano.novosI
	return plano
end

-- ---------- preparar: baixa, publica e carrega. Tudo que demora acontece aqui, fora do jogo ----------
function N.preparar(lote, plano, amb)
	local erros, pecas, imagens = {}, {}, {}
	local total, feito, parou = 0, 0, nil
	for _ in plano.malhas do total += 1 end
	for _ in plano.imagens do total += 1 end
	local function passo(t) feito += 1 amb.avisar(t, feito, total) end
	local function publicar(h, item, tipo, criar)
		if item.uri then return item.uri, nil end
		if parou then return nil, nil end
		if amb.cancelado() then parou = "cancelado" return nil, nil end
		local ok, obj = pcall(criar)
		if not ok then table.insert(erros, item.nome .. ": " .. tostring(obj)) return nil, nil end
		local uri, msg, parar = amb.publicar(obj, tipo, item.nome)
		if not uri then
			table.insert(erros, (parar and "" or item.nome .. ": ") .. msg)
			if parar then parou = msg end
			obj:Destroy()
			return nil, nil
		end
		amb.guardar(h, uri) -- gravado na hora: se algo falhar depois, o reenvio continua daqui
		return uri, obj
	end
	for h, item in plano.imagens do
		local i = lote.imagens[h]
		local uri, obj = publicar(h, item, Enum.AssetType.Image, function() return N.imagem(amb.baixar(h, i.blocos), i.w, i.h) end)
		imagens[h] = uri
		if obj then obj:Destroy() end
		passo("Textura: " .. item.nome)
	end
	for h, item in plano.malhas do
		local i = lote.malhas[h]
		local uri, obj = publicar(h, item, Enum.AssetType.Mesh, function() return N.malha(Http:JSONDecode(table.concat(amb.baixar(h, i.blocos)))) end)
		if obj then obj:Destroy() end
		if uri then
			if i.cores > 0 and amb.ler("corViva") == nil then
				local m = amb.reler(uri)
				if m then amb.guardar("corViva", N.coresVivas(m)) m:Destroy() end
			end
			for fid in item.fids do
				local ok, mp = pcall(amb.carregar, uri, fid)
				if ok then
					pecas[h] = pecas[h] or {}
					pecas[h][fid] = mp
				else
					table.insert(erros, item.nome .. ": " .. tostring(mp) .. ". Tente de novo em alguns minutos")
					pecas[h] = nil
					break
				end
			end
		end
		passo("Malha: " .. item.nome)
	end
	-- cor de face que não sobrevive ao envio usa a paleta
	local paleta
	for h in pecas do
		if lote.malhas[h].cores > 0 and amb.ler("corViva") == false then
			paleta = amb.ler("paleta")
			if not paleta and not parou then
				local uri, msg = amb.publicar(N.paleta(), Enum.AssetType.Image, "MeshRelay paleta")
				if uri then amb.guardar("paleta", uri) paleta = uri else table.insert(erros, "paleta de cores: " .. msg) end
			end
			break
		end
	end
	return { pecas = pecas, imagens = imagens, paleta = paleta, erros = erros, parou = parou }
end

-- ---------- aplicar: muda o jogo de uma vez, sem esperar por nada (um único Desfazer) ----------
local function cframe(t) return CFrame.new(unpack(t)) end
local function vet(t) return Vector3.new(t[1], t[2], t[3]) end
local function perto(a, b) -- CFrames iguais dentro do arredondamento
	return (a.Position - b.Position).Magnitude < 0.002 and (a.XVector - b.XVector).Magnitude < 0.002 and (a.YVector - b.YVector).Magnitude < 0.002
end
local function escalar(c, s) return c.Rotation + c.Position * s end
local MINIMO = 0.001

-- só troca a propriedade se ela ainda tem o valor que o próprio plugin colocou
local function trocar(p, prop, attr, valor)
	local antes = p:GetAttribute(attr)
	local agora = p[prop]
	local texto = typeof(agora) == "EnumItem" and agora.Name or agora
	local igual = antes == nil or texto == antes
	if typeof(antes) == "Color3" and typeof(texto) == "Color3" then igual = texto:ToHex() == antes:ToHex() end
	if type(antes) == "number" and type(texto) == "number" then igual = math.abs(antes - texto) < 1e-3 end
	if igual then p[prop] = valor end
	p:SetAttribute(attr, typeof(valor) == "EnumItem" and valor.Name or valor)
end

local function aparencia(p, dados, m, lote, pronto, opc, cores)
	local mapas = opc.materiais and m.mapas or {}
	local falta = false
	for _, h in mapas do if not pronto.imagens[h] then falta = true end end
	local sup = nil
	for _, f in p:GetChildren() do if f:GetAttribute("BB_Sup") then sup = f end end
	if falta and p:GetAttribute("BB_Mat") then return end -- textura falhou: fica a versão anterior
	local cor = dados.cor or m.cor
	if next(mapas) and falta then cor = { 163, 162, 165 } end
	trocar(p, "Color", "BB_Cor", Color3.fromRGB(cor[1], cor[2], cor[3]))
	trocar(p, "Transparency", "BB_Transp", m.transp or 0)
	trocar(p, "Reflectance", "BB_Refl", m.refl or 0)
	local ok, mt = pcall(function() return Enum.Material[m.material or "SmoothPlastic"] end)
	trocar(p, "Material", "BB_Material", ok and mt or Enum.Material.SmoothPlastic)
	if sup then sup:Destroy() end
	if next(mapas) and not falta then
		local s = Instance.new("SurfaceAppearance")
		s.Name = "MeshRelay"
		s:SetAttribute("BB_Sup", true)
		local function por(prop, k) if mapas[k] then s[prop] = pronto.imagens[mapas[k]] end end
		por("ColorMapContent", "cor") por("NormalMapContent", "normal") por("RoughnessMapContent", "rug") por("MetalnessMapContent", "metal") por("EmissiveMaskContent", "emis")
		if m.tinta then s.Color = Color3.fromRGB(m.tinta[1], m.tinta[2], m.tinta[3]) end
		s.AlphaMode = m.alfa and Enum.AlphaMode.Transparency or Enum.AlphaMode.Overlay
		if m.pixel then s.ResampleMode = Enum.ResamplerMode.Pixelated end
		if m.emisCor then s.EmissiveTint, s.EmissiveStrength = Color3.fromRGB(m.emisCor[1], m.emisCor[2], m.emisCor[3]), m.emisForca or 1 end
		s.Parent = p
	elseif cores and pronto.paleta then
		p.TextureContent = pronto.paleta
	end
	p:SetAttribute("BB_Mat", falta and "" or (opc.materiais and dados.mat or dados.mat .. "-"))
end

local function limpo(t) return (t:gsub("%c", " ")) end

function N.aplicar(lote, plano, pronto, amb, opc)
	local avisos, novos, mudados = {}, {}, {}
	local uidsDoLote, presentes = {}, {}
	local function anotar(n) uidsDoLote[n.uid] = true for _, f in n.filhos do anotar(f) end end
	for _, n in lote.nos do anotar(n) end
	for _, u in lote.presentes do presentes[u] = true end
	local apagados = {}
	for _, u in lote.apagados or {} do apagados[u] = true end
	-- oculto no Blender não é apagado: nem o que está dentro dele, nem quem o contém
	local function guardado(m, raiz)
		for _, d in m:GetDescendants() do
			local u = d:GetAttribute("BB_Id")
			if u and presentes[u] then return true end
		end
		local p = m.Parent
		while p and p ~= raiz.Parent do
			local u = p:GetAttribute("BB_Id")
			if u and presentes[u] then return true end
			p = p.Parent
		end
		return false
	end

	local function pecaNova(n, dados, modelo, escala)
		local colisao = n.colisao or opc.colisao
		local p = pronto.pecas[dados.malha][N.COLISAO[colisao] or "Hull"]:Clone()
		p.Name = #n.pecas == 1 and limpo(n.nome) or limpo(n.nome) .. " " .. dados.chave
		p.Size = vet(dados.tam):Max(Vector3.one * MINIMO) * escala
		p.CFrame = modelo.WorldPivot * CFrame.new(vet(dados.centro) * escala)
		p.CanCollide = colisao ~= "nenhuma"
		p.Anchored = opc.ancorado
		p.DoubleSided = dados.dupla == true
		p:SetAttribute("BB_Chave", dados.chave)
		p:SetAttribute("BB_Malha", dados.malha)
		p:SetAttribute("BB_Centro", vet(dados.centro))
		p:SetAttribute("BB_Tam", vet(dados.tam))
		aparencia(p, dados, lote.materiais[dados.mat], lote, pronto, opc, lote.malhas[dados.malha].cores > 0)
		p.Parent = modelo
	end

	local function pecaVelha(dados, p, escala)
		if dados.fixa then
			if p:GetAttribute("BB_Malha") ~= dados.malha then table.insert(avisos, p.Name .. ": a forma no Blender é aproximada; a geometria original ficou") end
			if p:GetAttribute("BB_Mat") ~= dados.mat and not p:IsA("MeshPart") then aparencia(p, dados, lote.materiais[dados.mat], lote, pronto, opc, false) end
			return
		end
		if p:GetAttribute("BB_Malha") ~= dados.malha and not pronto.pecas[dados.malha] then return end
		local converter = not p:IsA("MeshPart") and pronto.pecas[dados.malha] ~= nil
		local tamA, cenA = p:GetAttribute("BB_Tam") or p.Size / escala, p:GetAttribute("BB_Centro") or Vector3.zero
		local tamN, cenN = vet(dados.tam), vet(dados.centro)
		local base = tamA:Max(Vector3.one * MINIMO) * escala
		-- mudança de tamanho feita no Studio continua valendo sobre a malha nova
		local function razao(t, b) return b > 0.002 and math.abs(t / b - 1) > 1e-3 and t / b or 1 end
		local rz = Vector3.new(razao(p.Size.X, base.X), razao(p.Size.Y, base.Y), razao(p.Size.Z, base.Z))
		if converter then
			-- peça nativa que mudou de forma vira MeshPart, levando nome, atributos, tags, filhos e ligações
			local novo = pronto.pecas[dados.malha][fidDe(p, opc.colisao)]:Clone()
			novo.Name, novo.Size, novo.CFrame, novo.Color, novo.Material = p.Name, p.Size, p.CFrame, p.Color, p.Material
			novo.Transparency, novo.Reflectance, novo.Anchored, novo.CanCollide = p.Transparency, p.Reflectance, p.Anchored, p.CanCollide
			novo.DoubleSided = dados.dupla == true
			for k, v in p:GetAttributes() do novo:SetAttribute(k, v) end
			for _, t in CS:GetTags(p) do CS:AddTag(novo, t) end
			for _, f in p:GetChildren() do f.Parent = novo end
			local raiz = p:FindFirstAncestorWhichIsA("Model") or p.Parent
			for _, d in raiz:GetDescendants() do
				if d:IsA("JointInstance") or d:IsA("WeldConstraint") then
					if d.Part0 == p then d.Part0 = novo end
					if d.Part1 == p then d.Part1 = novo end
				elseif d:IsA("ObjectValue") and d.Value == p then d.Value = novo end
			end
			novo.Parent = p.Parent
			if raiz:IsA("Model") and raiz.PrimaryPart == p then raiz.PrimaryPart = novo end
			p.Parent = nil -- não destrói: o Desfazer traz de volta
			p = novo
			p:SetAttribute("BB_Malha", dados.malha)
		elseif p:GetAttribute("BB_Malha") ~= dados.malha then
			p:ApplyMesh(pronto.pecas[dados.malha][p.CollisionFidelity.Name])
			p.DoubleSided = dados.dupla == true
			p:SetAttribute("BB_Malha", dados.malha)
		end
		if (tamN - tamA).Magnitude > 1e-4 or (cenN - cenA).Magnitude > 1e-4 then
			local origem = p.CFrame * CFrame.new(-cenA * escala * rz)
			p.Size = tamN:Max(Vector3.one * MINIMO) * escala * rz
			p.CFrame = origem * CFrame.new(cenN * escala * rz)
			p:SetAttribute("BB_Tam", tamN)
			p:SetAttribute("BB_Centro", cenN)
		end
		local mat = opc.materiais and dados.mat or dados.mat .. "-"
		if p:GetAttribute("BB_Mat") ~= mat then
			if opc.parcial then
				for _, h in lote.materiais[dados.mat].mapas or {} do if opc.materiais and not pronto.imagens[h] then return end end
			end
			aparencia(p, dados, lote.materiais[dados.mat], lote, pronto, opc, lote.malhas[dados.malha].cores > 0)
		end
	end

	local function marcar(m, n)
		m:SetAttribute("BB_Id", n.uid)
		m:SetAttribute("BB_Nome", limpo(n.nome))
		m:SetAttribute("BB_Rel", cframe(n.cf))
		m:SetAttribute("BB_Dono", amb.dono)
		for k, v in n.attrs or {} do pcall(m.SetAttribute, m, k, v) end
		if m:GetAttribute("BB_Origem") == nil then m:SetAttribute("BB_Origem", "blender") end
		if not CS:HasTag(m, N.TAG) then CS:AddTag(m, N.TAG) end
	end

	-- cria um nó inteiro no lugar "pivo" (escala = escala do modelo que vai recebê-lo)
	local completo
	local function construir(n, pivo)
		local m = Instance.new("Model")
		m.Name = limpo(n.nome)
		m.WorldPivot = pivo
		for _, d in n.pecas do pecaNova(n, d, m, 1) end
		for _, f in n.filhos do construir(f, pivo * cframe(f.cf)).Parent = m end
		marcar(m, n)
		return m
	end

	local function atualizar(n, m, ind, raiz, visto)
		visto[n.uid] = true
		if m.Name == m:GetAttribute("BB_Nome") then m.Name = limpo(n.nome) end
		local escala = escalaDe(m)
		local tem, usadas = minhasPecas(m), {}
		for _, d in n.pecas do
			usadas[d.chave] = true
			if tem[d.chave] then for _, p in tem[d.chave] do pecaVelha(d, p, escala) end
			elseif pronto.pecas[d.malha] then pecaNova(n, d, m, escala) end
		end
		for k, ps in tem do
			if not usadas[k] then
				for _, p in ps do
					for _, f in p:GetChildren() do if not f:GetAttribute("BB_Sup") then f.Parent = m table.insert(avisos, n.nome .. ": '" .. f.Name .. "' foi guardado no Model, porque a peça dele saiu no Blender") end end
					p:Destroy()
				end
			end
		end
		for _, f in n.filhos do
			local alvos = ind[f.uid]
			if not alvos then
				if opc.parcial and not completo(f) then continue end
				local c = construir(f, quadro(m, escala) * escalar(cframe(f.cf), escala))
				if math.abs(escala - 1) > 1e-6 then c:ScaleTo(escala) end
				c.Parent = m
				local function ver(q) visto[q.uid] = true for _, w in q.filhos do ver(w) end end
				ver(f)
			else
				for _, c in alvos do
					local relN, relA = cframe(f.cf), c:GetAttribute("BB_Rel")
					local paiAntes = c.Parent
					local mudouPai = paiAntes ~= m and paiAntes and paiAntes:GetAttribute("BB_Id") ~= n.uid and paiAntes:GetAttribute("BB_Id") ~= nil
					local cur = quadro(m, escala):ToObjectSpace(quadro(c, escala))
					cur = cur.Rotation + cur.Position / escala
					if mudouPai then c.Parent = m end
					if mudouPai or not relA then mover(c, quadro(m, escala) * escalar(relN, escala), escala)
					elseif not perto(relA, relN) then
						if perto(cur, relA) or opc.posicaoBlender then mover(c, quadro(m, escala) * escalar(relN, escala), escala)
						elseif not perto(cur, relN) then table.insert(avisos, f.nome .. ": foi movido no Blender e no Studio; ficou como está no Studio") end
					end
					atualizar(f, c, ind, raiz, visto)
				end
			end
		end
		marcar(m, n)
	end

	function completo(n)
		for _, d in n.pecas do
			local q = plano.malhas[d.malha]
			if q and not pronto.pecas[d.malha] then return false end
		end
		for _, f in n.filhos do if not completo(f) then return false end end
		return true
	end

	for _, r in plano.raizes do
		local n = r.no
		if r.pular then table.insert(avisos, n.nome .. ": nenhuma cópia selecionada no Studio")
		elseif not completo(n) and not (opc.parcial and #r.alvos > 0) then table.insert(avisos, n.nome .. ": não foi alterado, porque faltou uma malha")
		elseif #r.alvos == 0 then table.insert(novos, construir(n, cframe(n.cf)))
		else
			for _, a in r.alvos do
				local visto = {}
				-- cada cópia fica onde foi colocada no Studio; só com "vale o Blender" o movimento do modelo vem junto
				local antes = a.raiz:GetAttribute("BB_Rel")
				if opc.posicaoBlender and #r.alvos == 1 and antes and not semQuadro(a.raiz) and not perto(antes, cframe(n.cf)) then
					local e = escalaDe(a.raiz)
					mover(a.raiz, cframe(n.cf), e)
				end
				atualizar(n, a.raiz, a.ind, a.raiz, visto)
				for uid, ms in a.ind do
					if not visto[uid] and not uidsDoLote[uid] and not presentes[uid] then
						for _, m in ms do
							if m.Parent == nil or guardado(m, a.raiz) then continue end
							-- o que nasceu no Studio só sai se o Blender disser que apagou de propósito
							if m:GetAttribute("BB_Origem") == "studio" and not apagados[uid] then table.insert(avisos, m.Name .. ": não veio neste envio; não apaguei") continue end
							if not opc.apagar then table.insert(avisos, m.Name .. ": apagado no Blender; continua no Studio (opção Apagar está desligada)")
							elseif contemDoUsuario(m) then table.insert(avisos, m.Name .. ": foi apagado no Blender, mas tem coisas suas dentro; não apaguei")
							else m:Destroy() end
						end
					end
				end
				table.insert(mudados, a.raiz)
			end
		end
	end
	-- novos entram juntos, mantendo a distância entre eles
	if #novos > 0 then
		local desl = Vector3.zero
		if opc.pertoDaCamera then
			local mn, mx = Vector3.one * math.huge, Vector3.one * -math.huge
			for _, m in novos do
				for _, p in m:GetDescendants() do
					if p:IsA("BasePart") then
						local c, h = p.CFrame, p.Size / 2
						local e = Vector3.new(
							math.abs(c.XVector.X) * h.X + math.abs(c.YVector.X) * h.Y + math.abs(c.ZVector.X) * h.Z,
							math.abs(c.XVector.Y) * h.X + math.abs(c.YVector.Y) * h.Y + math.abs(c.ZVector.Y) * h.Z,
							math.abs(c.XVector.Z) * h.X + math.abs(c.YVector.Z) * h.Y + math.abs(c.ZVector.Z) * h.Z)
						mn, mx = mn:Min(c.Position - e), mx:Max(c.Position + e)
					end
				end
			end
			desl = amb.foco((mx - mn).Magnitude) - Vector3.new((mn.X + mx.X) / 2, mn.Y, (mn.Z + mx.Z) / 2)
		end
		for _, m in novos do
			if desl ~= Vector3.zero then m:PivotTo(m:GetPivot() + desl) end
			m.Parent = amb.destino or workspace
		end
	end
	return { novos = novos, mudados = mudados, avisos = avisos }
end

-- sem publicar nada: aplica posição, tamanho, cor, material, nomes e o que já existe na conta
function N.leve(lote, plano, amb, opc)
	local so = table.clone(plano)
	so.malhas, so.imagens, so.paleta = {}, {}, false
	for h, m in plano.malhas do if m.uri then so.malhas[h] = m end end
	for h, i in plano.imagens do if i.uri then so.imagens[h] = i end end
	local semPublicar = table.clone(amb)
	semPublicar.publicar = function() return nil, "sem publicar", true end
	local o = table.clone(opc)
	o.parcial = true
	return N.importar(lote, so, semPublicar, o)
end

-- ---------- tudo junto ----------
-- gravar(nome, f) roda f numa gravação de Desfazer; só a parte que muda o jogo passa por ela
function N.importar(lote, plano, amb, opc)
	local pronto = N.preparar(lote, plano, amb)
	-- Content em vez de texto, aceitando imagem em memória nos testes
	for h, u in pronto.imagens do if type(u) == "string" then pronto.imagens[h] = Content.fromUri(u) end end
	if type(pronto.paleta) == "string" then pronto.paleta = Content.fromUri(pronto.paleta) end
	if pronto.parou then return { novos = {}, mudados = {}, avisos = {}, erros = pronto.erros, parou = pronto.parou } end
	-- o jogo pode ter mudado durante o envio: refaz a lista de cópias com o que existe agora
	local agora = N.planejar(lote, amb, opc)
	for h, m in agora.malhas do
		for fid in m.fids do
			if not (pronto.pecas[h] and pronto.pecas[h][fid]) then
				if opc.parcial or (plano.malhas[h] and not pronto.pecas[h]) then continue end
				return { novos = {}, mudados = {}, avisos = {}, erros = { "o jogo mudou durante o envio; clique em Importar de novo" } }
			end
		end
	end
	local r = amb.gravar("MeshRelay", function() return N.aplicar(lote, agora, pronto, amb, opc) end)
	for _, ps in pronto.pecas do for _, p in ps do p:Destroy() end end
	r.erros = pronto.erros
	return r
end

return N
