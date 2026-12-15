package com.example.engine

import java.io.ByteArrayOutputStream
import java.nio.ByteBuffer
import java.nio.ByteOrder
import kotlin.math.abs

class SharkVmException(message: String) : Exception(message)

data class VmInstruction(
    val op: String,
    val longArg: Long? = null,
    val intArg: Int? = null,
    val intArg2: Int? = null
)

data class CompiledFunction(
    val name: String,
    val arity: Int,
    val locals: Int,
    val instructions: List<VmInstruction>
)

data class VmExecutionResult(
    val stdout: String,
    val instructionsExecuted: Int,
    val stepLimit: Int,
    val bytecode: ByteArray,
    val disassembly: String,
    val sourceSha256: String,
    val bytecodeSha256: String,
    val peakFrames: Int,
    val heapArrays: Int,
    val heapElements: Int,
    val wallMillis: Long
)

object SharkVmEngine {
    const val COMPILER_VERSION = "0.5-dev-hardening-kt"
    const val MAX_LOCALS = 1024
    const val MAX_CALL_DEPTH = 128
    const val MAX_OPERAND_STACK = 65536
    const val MAX_ARRAY_LENGTH = 65536
    const val MAX_HEAP_ELEMENTS = 65536
    const val MAX_ARRAYS = 4096
    const val MAX_SOURCE_BYTES = 65536
    const val MAX_PARSE_NESTING = 128
    const val MAX_EXPRESSION_CHAIN = 128
    const val DEFAULT_STEP_LIMIT = 50_000_000 // documented SharkVM bound (SPEC.md)

    private val KEYWORDS = setOf("let", "print", "putc", "if", "else", "while", "fun", "return", "array")
    private val IDENT_REGEX = Regex("[A-Za-z_]\\w*")
    private val TOKEN_REGEX = Regex("\\s+|//[^\\n]*|\\d+|[A-Za-z_]\\w*|==|!=|<=|>=|[=;<>{}(),\\[\\]+\\-*/%<>!]")

    private val OPS = mapOf(
        "PUSH" to 1, "LOAD" to 2, "STORE" to 3,
        "ADD" to 16, "SUB" to 17, "MUL" to 18, "NEG" to 19,
        "CMP_EQ" to 33, "CMP_NE" to 34, "CMP_LT" to 35, "CMP_LE" to 36, "CMP_GT" to 37, "CMP_GE" to 38,
        "BRZ" to 40, "BRNZ" to 41, "JMP" to 42,
        "DIV" to 43, "MOD" to 44,
        "PRINT" to 32, "PUTC" to 45,
        "CALL" to 46, "RET" to 47, "NEW_ARRAY" to 48,
        "LOAD_INDEX" to 49, "STORE_INDEX" to 50, "MISSING_RET" to 51, "POP" to 52,
        "HALT" to 255
    )

    private val CMP_OPS = mapOf(
        "==" to "CMP_EQ", "!=" to "CMP_NE",
        "<" to "CMP_LT", "<=" to "CMP_LE",
        ">" to "CMP_GT", ">=" to "CMP_GE"
    )

    fun tokenize(src: String): List<String> {
        val bytes = src.toByteArray(Charsets.UTF_8)
        if (bytes.size > MAX_SOURCE_BYTES) {
            throw SharkVmException("Source exceeds $MAX_SOURCE_BYTES UTF-8 bytes")
        }
        val out = mutableListOf<String>()
        var pos = 0
        while (pos < src.length) {
            val match = TOKEN_REGEX.matchAt(src, pos)
                ?: throw SharkVmException("Invalid character '${src[pos]}' at position $pos")
            val token = match.value
            if (!token.first().isWhitespace() && !token.startsWith("//")) {
                out.add(token)
            }
            pos = match.range.last + 1
        }

        val stack = ArrayDeque<String>()
        val closing = mapOf(")" to "(", "}" to "{", "]" to "[")
        var minusChain = 0
        for (token in out) {
            when (token) {
                "(", "{", "[" -> {
                    stack.addLast(token)
                    if (stack.size > MAX_PARSE_NESTING) {
                        throw SharkVmException("Parse nesting limit exceeded ($MAX_PARSE_NESTING)")
                    }
                }
                ")", "}", "]" -> {
                    if (stack.isNotEmpty() && stack.last() == closing[token]) {
                        stack.removeLast()
                    }
                }
            }
            if (token == "-") {
                minusChain++
                if (minusChain > MAX_PARSE_NESTING) {
                    throw SharkVmException("Parse nesting limit exceeded ($MAX_PARSE_NESTING)")
                }
            } else {
                minusChain = 0
            }
        }
        out.add("<EOF>")
        return out
    }

    private sealed interface Expr {
        data class Num(val value: Long) : Expr
        data class Var(val slot: Int) : Expr
        data class Neg(val inner: Expr) : Expr
        data class Bin(val op: String, val left: Expr, val right: Expr) : Expr
        data class Cmp(val op: String, val left: Expr, val right: Expr) : Expr
        data class Call(val fnId: Int, val args: List<Expr>) : Expr
        data class NewArray(val size: Expr) : Expr
        data class Index(val slot: Int, val index: Expr) : Expr
    }

    private sealed interface Stmt {
        data class Let(val slot: Int, val value: Expr) : Stmt
        data class SetVar(val slot: Int, val value: Expr) : Stmt
        data class IndexSet(val slot: Int, val index: Expr, val value: Expr) : Stmt
        data class Print(val value: Expr) : Stmt
        data class Putc(val value: Expr) : Stmt
        data class Return(val value: Expr) : Stmt
        data class ExprStmt(val value: Expr) : Stmt
        data class If(val cond: Expr, val thenBranch: List<Stmt>, val elseBranch: List<Stmt>?) : Stmt
        data class While(val cond: Expr, val body: List<Stmt>) : Stmt
    }

    private data class ParsedFunction(
        val name: String,
        val arity: Int,
        val locals: Int,
        val body: List<Stmt>
    )

    private class Parser(source: String) {
        private val tokens = tokenize(source)
        private var pos = 0
        private val signatures = LinkedHashMap<String, Pair<Int, Int>>() // name -> (fnId, arity)

        private fun peek(offset: Int = 0): String =
            tokens[(pos + offset).coerceAtMost(tokens.lastIndex)]

        private fun eat(expected: String? = null): String {
            val tok = peek()
            if (expected != null && tok != expected) {
                throw SharkVmException("Expected '$expected', got '$tok'")
            }
            pos++
            return tok
        }

        private fun ident(): String {
            val tok = peek()
            if (!IDENT_REGEX.matches(tok) || tok in KEYWORDS) {
                throw SharkVmException("Invalid identifier: $tok")
            }
            return eat()
        }

        private fun lookup(name: String, scopes: List<MutableMap<String, Int>>): Int {
            for (i in scopes.lastIndex downTo 0) {
                scopes[i][name]?.let { return it }
            }
            throw SharkVmException("Undefined variable: $name")
        }

        private fun parseBlock(
            scopes: MutableList<MutableMap<String, Int>>,
            nextSlot: IntArray,
            paramsScope: Boolean = false
        ): List<Stmt> {
            eat("{")
            if (!paramsScope) scopes.add(mutableMapOf())
            val stmts = mutableListOf<Stmt>()
            while (peek() != "}") {
                if (peek() == "<EOF>") throw SharkVmException("Unterminated block")
                stmts.add(parseStmt(scopes, nextSlot))
            }
            eat("}")
            if (!paramsScope) scopes.removeAt(scopes.lastIndex)
            return stmts
        }

        private fun parseStmt(scopes: MutableList<MutableMap<String, Int>>, nextSlot: IntArray): Stmt {
            val t = peek()
            return when {
                t == "let" -> {
                    eat()
                    val name = ident()
                    val currentScope = scopes.last()
                    if (name in currentScope) throw SharkVmException("Duplicate variable: $name")
                    eat("=")
                    val value = parseComparison(scopes)
                    eat(";")
                    val slot = nextSlot[0]++
                    if (slot >= MAX_LOCALS) throw SharkVmException("Too many local variables (max $MAX_LOCALS)")
                    currentScope[name] = slot
                    Stmt.Let(slot, value)
                }
                t == "print" -> {
                    eat()
                    val value = parseComparison(scopes)
                    eat(";")
                    Stmt.Print(value)
                }
                t == "putc" -> {
                    eat()
                    val value = parseComparison(scopes)
                    eat(";")
                    Stmt.Putc(value)
                }
                t == "return" -> {
                    eat()
                    val value = parseComparison(scopes)
                    eat(";")
                    Stmt.Return(value)
                }
                t == "if" -> {
                    eat()
                    eat("(")
                    val cond = parseComparison(scopes)
                    eat(")")
                    val yes = parseBlock(scopes, nextSlot)
                    val no = if (peek() == "else") {
                        eat()
                        parseBlock(scopes, nextSlot)
                    } else null
                    Stmt.If(cond, yes, no)
                }
                t == "while" -> {
                    eat()
                    eat("(")
                    val cond = parseComparison(scopes)
                    eat(")")
                    val body = parseBlock(scopes, nextSlot)
                    Stmt.While(cond, body)
                }
                t == "fun" || t == "array" -> throw SharkVmException("Unexpected '$t' in statement")
                IDENT_REGEX.matches(t) && peek(1) == "[" -> {
                    val name = eat()
                    val slot = lookup(name, scopes)
                    eat("[")
                    val idx = parseExpr(scopes)
                    eat("]")
                    if (peek() == "=") {
                        eat()
                        val value = parseComparison(scopes)
                        eat(";")
                        Stmt.IndexSet(slot, idx, value)
                    } else {
                        eat(";")
                        Stmt.ExprStmt(Expr.Index(slot, idx))
                    }
                }
                IDENT_REGEX.matches(t) && peek(1) == "=" -> {
                    val name = eat()
                    val slot = lookup(name, scopes)
                    eat("=")
                    val value = parseComparison(scopes)
                    eat(";")
                    Stmt.SetVar(slot, value)
                }
                else -> {
                    val value = parseComparison(scopes)
                    eat(";")
                    Stmt.ExprStmt(value)
                }
            }
        }

        private fun parseFactor(scopes: List<MutableMap<String, Int>>): Expr {
            val t = peek()
            if (t == "-") {
                eat()
                return Expr.Neg(parseFactor(scopes))
            }
            if (t == "(") {
                eat()
                val node = parseComparison(scopes)
                eat(")")
                return node
            }
            if (t.all { it.isDigit() } && t.isNotEmpty()) {
                val raw = eat()
                val num = raw.toLongOrNull() ?: throw SharkVmException("Integer literal exceeds signed i64: $raw")
                return Expr.Num(num)
            }
            if (t == "array") {
                eat()
                eat("(")
                val size = parseExpr(scopes)
                eat(")")
                return Expr.NewArray(size)
            }
            val name = ident()
            if (peek() == "(") {
                eat()
                val args = mutableListOf<Expr>()
                if (peek() != ")") {
                    args.add(parseComparison(scopes))
                    while (peek() == ",") {
                        eat()
                        args.add(parseComparison(scopes))
                    }
                }
                eat(")")
                val sig = signatures[name] ?: throw SharkVmException("Undefined function: $name")
                if (args.size != sig.second) {
                    throw SharkVmException("Function '$name' expects ${sig.second} arguments, got ${args.size}")
                }
                return Expr.Call(sig.first, args)
            }
            val slot = lookup(name, scopes)
            if (peek() == "[") {
                eat()
                val idx = parseExpr(scopes)
                eat("]")
                return Expr.Index(slot, idx)
            }
            return Expr.Var(slot)
        }

        private fun parseTerm(scopes: List<MutableMap<String, Int>>): Expr {
            var node = parseFactor(scopes)
            var ops = 0
            while (peek() in listOf("*", "/", "%")) {
                if (++ops > MAX_EXPRESSION_CHAIN) {
                    throw SharkVmException("Expression chain limit exceeded ($MAX_EXPRESSION_CHAIN)")
                }
                val op = eat()
                node = Expr.Bin(op, node, parseFactor(scopes))
            }
            return node
        }

        private fun parseExpr(scopes: List<MutableMap<String, Int>>): Expr {
            var node = parseTerm(scopes)
            var ops = 0
            while (peek() in listOf("+", "-")) {
                if (++ops > MAX_EXPRESSION_CHAIN) {
                    throw SharkVmException("Expression chain limit exceeded ($MAX_EXPRESSION_CHAIN)")
                }
                val op = eat()
                node = Expr.Bin(op, node, parseTerm(scopes))
            }
            return node
        }

        private fun parseComparison(scopes: List<MutableMap<String, Int>>): Expr {
            val node = parseExpr(scopes)
            val op = peek()
            if (op in CMP_OPS) {
                eat()
                return Expr.Cmp(op, node, parseExpr(scopes))
            }
            return node
        }

        fun parse(): List<ParsedFunction> {
            // Pass 1: discover function signatures to allow forward calls
            var cursor = 0
            while (cursor < tokens.lastIndex) {
                if (tokens[cursor] != "fun") {
                    cursor++
                    continue
                }
                val name = tokens.getOrElse(cursor + 1) { "<EOF>" }
                if (!IDENT_REGEX.matches(name) || name in KEYWORDS) {
                    throw SharkVmException("Invalid function name: $name")
                }
                if (name in signatures) throw SharkVmException("Duplicate function: $name")
                var j = cursor + 2
                if (tokens.getOrElse(j) { "" } != "(") {
                    throw SharkVmException("Expected '(' after function name '$name'")
                }
                j++
                var arity = 0
                var expectName = true
                while (j < tokens.size && tokens[j] != ")") {
                    if (expectName) {
                        val arg = tokens[j]
                        if (!IDENT_REGEX.matches(arg) || arg in KEYWORDS) {
                            throw SharkVmException("Invalid parameter: $arg")
                        }
                        arity++
                        j++
                        expectName = false
                    } else if (tokens[j] == ",") {
                        j++
                        expectName = true
                    } else {
                        throw SharkVmException("Malformed parameter list in '$name'")
                    }
                }
                if (j >= tokens.size || (expectName && arity > 0)) {
                    throw SharkVmException("Malformed parameter list in '$name'")
                }
                signatures[name] = (signatures.size + 1) to arity
                cursor = j + 1
            }

            // Pass 2: parse main and function bodies
            val declarations = mutableListOf<ParsedFunction>()
            val mainStmts = mutableListOf<Stmt>()
            val mainScopes = mutableListOf<MutableMap<String, Int>>(mutableMapOf())
            val mainNextSlot = intArrayOf(0)
            pos = 0

            while (peek() != "<EOF>") {
                if (peek() != "fun") {
                    mainStmts.add(parseStmt(mainScopes, mainNextSlot))
                    continue
                }
                eat("fun")
                val name = ident()
                eat("(")
                val params = mutableListOf<String>()
                if (peek() != ")") {
                    params.add(ident())
                    while (peek() == ",") {
                        eat()
                        params.add(ident())
                    }
                }
                eat(")")
                val fnScopes = mutableListOf<MutableMap<String, Int>>(mutableMapOf())
                val fnNextSlot = intArrayOf(0)
                for (p in params) {
                    if (p in fnScopes[0]) throw SharkVmException("Duplicate parameter: $p")
                    fnScopes[0][p] = fnNextSlot[0]++
                }
                val body = parseBlock(fnScopes, fnNextSlot, paramsScope = true)
                declarations.add(ParsedFunction(name, params.size, fnNextSlot[0], body))
            }

            val ordered = arrayOfNulls<ParsedFunction>(signatures.size + 1)
            ordered[0] = ParsedFunction("main", 0, mainNextSlot[0], mainStmts)
            for (fn in declarations) {
                val id = signatures[fn.name]?.first ?: throw SharkVmException("Invalid function table")
                ordered[id] = fn
            }
            return ordered.map { it ?: throw SharkVmException("Invalid function table") }
        }
    }

    private fun instructionByteSize(op: String): Int = when (op) {
        "PUSH" -> 9
        "LOAD", "STORE" -> 3
        "BRZ", "BRNZ", "JMP", "CALL" -> 5
        else -> 1
    }

    fun compile(source: String): List<CompiledFunction> {
        val parsed = Parser(source).parse()
        return parsed.mapIndexed { fid, fn ->
            val ins = mutableListOf<VmInstruction>()
            val fixups = mutableListOf<Pair<Int, String>>()
            val labels = mutableMapOf<String, Int>()
            var labelCounter = 0

            fun offset(endExclusive: Int): Int {
                var sum = 0
                for (i in 0 until endExclusive) sum += instructionByteSize(ins[i].op)
                return sum
            }

            fun emit(op: String, longArg: Long? = null, intArg: Int? = null, intArg2: Int? = null): Int {
                ins.add(VmInstruction(op, longArg, intArg, intArg2))
                return ins.lastIndex
            }

            fun newLabel(): String = "L${labelCounter++}"
            fun bindLabel(name: String) {
                labels[name] = offset(ins.size)
            }

            fun emitJump(op: String, target: String) {
                val idx = emit(op, intArg = 0)
                fixups.add(idx to target)
            }

            fun emitExpr(expr: Expr) {
                when (expr) {
                    is Expr.Num -> emit("PUSH", longArg = expr.value)
                    is Expr.Var -> emit("LOAD", intArg = expr.slot)
                    is Expr.Neg -> {
                        emitExpr(expr.inner)
                        emit("NEG")
                    }
                    is Expr.Bin -> {
                        emitExpr(expr.left)
                        emitExpr(expr.right)
                        val opName = when (expr.op) {
                            "+" -> "ADD"
                            "-" -> "SUB"
                            "*" -> "MUL"
                            "/" -> "DIV"
                            "%" -> "MOD"
                            else -> throw SharkVmException("Unknown operator: ${expr.op}")
                        }
                        emit(opName)
                    }
                    is Expr.Cmp -> {
                        emitExpr(expr.left)
                        emitExpr(expr.right)
                        emit(CMP_OPS[expr.op] ?: throw SharkVmException("Unknown comparison: ${expr.op}"))
                    }
                    is Expr.Call -> {
                        expr.args.forEach { emitExpr(it) }
                        emit("CALL", intArg = expr.fnId, intArg2 = expr.args.size)
                    }
                    is Expr.NewArray -> {
                        emitExpr(expr.size)
                        emit("NEW_ARRAY")
                    }
                    is Expr.Index -> {
                        emit("LOAD", intArg = expr.slot)
                        emitExpr(expr.index)
                        emit("LOAD_INDEX")
                    }
                }
            }

            fun emitStmts(stmts: List<Stmt>) {
                for (stmt in stmts) {
                    when (stmt) {
                        is Stmt.Let -> {
                            emitExpr(stmt.value)
                            emit("STORE", intArg = stmt.slot)
                        }
                        is Stmt.SetVar -> {
                            emitExpr(stmt.value)
                            emit("STORE", intArg = stmt.slot)
                        }
                        is Stmt.IndexSet -> {
                            emit("LOAD", intArg = stmt.slot)
                            emitExpr(stmt.index)
                            emitExpr(stmt.value)
                            emit("STORE_INDEX")
                        }
                        is Stmt.Print -> {
                            emitExpr(stmt.value)
                            emit("PRINT")
                        }
                        is Stmt.Putc -> {
                            emitExpr(stmt.value)
                            emit("PUTC")
                        }
                        is Stmt.Return -> {
                            if (fid == 0) throw SharkVmException("return is not allowed in main")
                            emitExpr(stmt.value)
                            emit("RET")
                        }
                        is Stmt.ExprStmt -> {
                            emitExpr(stmt.value)
                            emit("POP")
                        }
                        is Stmt.If -> {
                            emitExpr(stmt.cond)
                            val elseLabel = newLabel()
                            emitJump("BRZ", elseLabel)
                            emitStmts(stmt.thenBranch)
                            if (stmt.elseBranch != null) {
                                val endLabel = newLabel()
                                emitJump("JMP", endLabel)
                                bindLabel(elseLabel)
                                emitStmts(stmt.elseBranch)
                                bindLabel(endLabel)
                            } else {
                                bindLabel(elseLabel)
                            }
                        }
                        is Stmt.While -> {
                            val topLabel = newLabel()
                            val endLabel = newLabel()
                            bindLabel(topLabel)
                            emitExpr(stmt.cond)
                            emitJump("BRZ", endLabel)
                            emitStmts(stmt.body)
                            emitJump("JMP", topLabel)
                            bindLabel(endLabel)
                        }
                    }
                }
            }

            emitStmts(fn.body)
            if (fid == 0) emit("HALT") else emit("MISSING_RET")

            for ((idx, target) in fixups) {
                val targetOff = labels[target] ?: throw SharkVmException("Undefined label: $target")
                val rel = targetOff - (offset(idx) + instructionByteSize(ins[idx].op))
                ins[idx] = ins[idx].copy(intArg = rel)
            }

            CompiledFunction(fn.name, fn.arity, fn.locals, ins)
        }
    }

    fun encodeV2(functions: List<CompiledFunction>): ByteArray {
        val payload = ByteArrayOutputStream()
        // FN05 + uint16 function count
        payload.write("FN05".toByteArray(Charsets.US_ASCII))
        payload.write(le16(functions.size))

        for (fn in functions) {
            val nameBytes = fn.name.toByteArray(Charsets.UTF_8)
            val body = ByteArrayOutputStream()
            for (inst in fn.instructions) {
                val opcode = OPS[inst.op] ?: throw SharkVmException("Unknown opcode: ${inst.op}")
                body.write(opcode)
                when (inst.op) {
                    "PUSH" -> body.write(le64(inst.longArg ?: 0L))
                    "LOAD", "STORE" -> body.write(le16(inst.intArg ?: 0))
                    "BRZ", "BRNZ", "JMP" -> body.write(le32(inst.intArg ?: 0))
                    "CALL" -> {
                        body.write(le16(inst.intArg ?: 0))
                        body.write(le16(inst.intArg2 ?: 0))
                    }
                }
            }
            val bodyBytes = body.toByteArray()
            payload.write(le16(fn.arity))
            payload.write(le16(fn.locals))
            payload.write(le16(nameBytes.size))
            payload.write(le32(bodyBytes.size))
            payload.write(nameBytes)
            payload.write(bodyBytes)
        }

        val payloadBytes = payload.toByteArray()
        val full = ByteArrayOutputStream()
        full.write("SBVM".toByteArray(Charsets.US_ASCII))
        full.write(2) // bytecode v2
        full.write(le16(functions.size))
        full.write(le32(payloadBytes.size))
        full.write(payloadBytes)
        return full.toByteArray()
    }

    fun disassemble(functions: List<CompiledFunction>): String {
        val sb = StringBuilder()
        functions.forEachIndexed { fid, fn ->
            sb.append("FUNCTION $fid ${fn.name} arity=${fn.arity} locals=${fn.locals}\n")
            for (inst in fn.instructions) {
                when (inst.op) {
                    "PUSH" -> sb.append("  PUSH ${inst.longArg}\n")
                    "LOAD", "STORE" -> sb.append("  ${inst.op} ${inst.intArg}\n")
                    "BRZ", "BRNZ", "JMP" -> sb.append("  ${inst.op} offset=${inst.intArg}\n")
                    "CALL" -> sb.append("  CALL fn=${inst.intArg},argc=${inst.intArg2}\n")
                    else -> sb.append("  ${inst.op}\n")
                }
            }
        }
        return sb.toString().trimEnd()
    }

    private sealed interface VmValue {
        data class IntVal(val v: Long) : VmValue
        data class ArrayRef(val handle: Int) : VmValue
    }

    private data class DecodedFn(
        val name: String,
        val arity: Int,
        val locals: Int,
        val start: Int,
        val end: Int
    )

    private class CallFrame(
        val fid: Int,
        var pc: Int,
        val base: Int,
        val locals: Array<VmValue>
    )

    private fun truncDivMod(a: Long, b: Long): Pair<Long, Long> {
        if (b == 0L) throw SharkVmException("Division by zero")
        if (a == Long.MIN_VALUE && b == -1L) throw SharkVmException("Integer division overflow")
        val q = a / b
        val r = a % b
        return q to r
    }

    fun run(source: String, maxSteps: Int = DEFAULT_STEP_LIMIT): VmExecutionResult {
        val startNs = System.nanoTime()
        val compiled = compile(source)
        val binary = encodeV2(compiled)
        val disasm = disassemble(compiled)
        val sourceHash = HashUtil.sha256Hex(source)
        val bytecodeHash = HashUtil.sha256Hex(binary)

        val buf = ByteBuffer.wrap(binary).order(ByteOrder.LITTLE_ENDIAN)
        if (binary.size < 11) throw SharkVmException("Truncated header")
        val magic = String(binary, 0, 4, Charsets.US_ASCII)
        val version = binary[4].toInt() and 0xFF
        val fnCount = buf.getShort(5).toInt() and 0xFFFF
        val payloadSize = buf.getInt(7)
        if (magic != "SBVM" || version != 2 || binary.size != 11 + payloadSize) {
            throw SharkVmException("Invalid SharkByte container")
        }

        var pos = 11
        val tag = String(binary, pos, 4, Charsets.US_ASCII)
        val v2Count = buf.getShort(pos + 4).toInt() and 0xFFFF
        pos += 6
        if (tag != "FN05" || v2Count != fnCount || v2Count == 0) {
            throw SharkVmException("Invalid v2 function table")
        }

        val fns = mutableListOf<DecodedFn>()
        for (i in 0 until v2Count) {
            val arity = buf.getShort(pos).toInt() and 0xFFFF
            val localsCount = buf.getShort(pos + 2).toInt() and 0xFFFF
            val nameLen = buf.getShort(pos + 4).toInt() and 0xFFFF
            val codeLen = buf.getInt(pos + 6)
            pos += 10
            val name = String(binary, pos, nameLen, Charsets.UTF_8)
            val codeStart = pos + nameLen
            val codeEnd = codeStart + codeLen
            fns.add(DecodedFn(name, arity, localsCount, codeStart, codeEnd))
            pos = codeEnd
        }

        val frames = ArrayDeque<CallFrame>()
        frames.addLast(CallFrame(0, fns[0].start, 0, Array(fns[0].locals) { VmValue.IntVal(0L) }))
        val stack = ArrayDeque<VmValue>()
        val output = StringBuilder()
        val heap = HashMap<Int, LongArray>()
        var nextHandle = 1
        var heapElements = 0
        var peakFrames = 1
        var steps = 0

        fun popVal(): VmValue {
            if (stack.isEmpty()) throw SharkVmException("Stack underflow")
            return stack.removeLast()
        }

        fun popInt(): Long {
            val v = popVal()
            if (v !is VmValue.IntVal) throw SharkVmException("Expected integer value")
            return v.v
        }

        while (frames.isNotEmpty()) {
            val frame = frames.last()
            val fn = fns[frame.fid]
            if (frame.pc >= fn.end) throw SharkVmException("Missing HALT")
            if (steps >= maxSteps) throw SharkVmException("Execution step limit exceeded ($maxSteps)")
            steps++

            val op = binary[frame.pc].toInt() and 0xFF
            frame.pc++

            when (op) {
                1 -> { // PUSH
                    val v = buf.getLong(frame.pc)
                    frame.pc += 8
                    stack.addLast(VmValue.IntVal(v))
                }
                2 -> { // LOAD
                    val idx = buf.getShort(frame.pc).toInt() and 0xFFFF
                    frame.pc += 2
                    if (idx >= frame.locals.size) throw SharkVmException("Invalid local index")
                    stack.addLast(frame.locals[idx])
                }
                3 -> { // STORE
                    val idx = buf.getShort(frame.pc).toInt() and 0xFFFF
                    frame.pc += 2
                    if (idx >= frame.locals.size) throw SharkVmException("Invalid local index")
                    frame.locals[idx] = popVal()
                }
                16 -> { val b = popInt(); val a = popInt(); stack.addLast(VmValue.IntVal(a + b)) }
                17 -> { val b = popInt(); val a = popInt(); stack.addLast(VmValue.IntVal(a - b)) }
                18 -> { val b = popInt(); val a = popInt(); stack.addLast(VmValue.IntVal(a * b)) }
                19 -> { val a = popInt(); stack.addLast(VmValue.IntVal(-a)) }
                43 -> { val b = popInt(); val a = popInt(); stack.addLast(VmValue.IntVal(truncDivMod(a, b).first)) }
                44 -> { val b = popInt(); val a = popInt(); stack.addLast(VmValue.IntVal(truncDivMod(a, b).second)) }
                33 -> { val b = popInt(); val a = popInt(); stack.addLast(VmValue.IntVal(if (a == b) 1L else 0L)) }
                34 -> { val b = popInt(); val a = popInt(); stack.addLast(VmValue.IntVal(if (a != b) 1L else 0L)) }
                35 -> { val b = popInt(); val a = popInt(); stack.addLast(VmValue.IntVal(if (a < b) 1L else 0L)) }
                36 -> { val b = popInt(); val a = popInt(); stack.addLast(VmValue.IntVal(if (a <= b) 1L else 0L)) }
                37 -> { val b = popInt(); val a = popInt(); stack.addLast(VmValue.IntVal(if (a > b) 1L else 0L)) }
                38 -> { val b = popInt(); val a = popInt(); stack.addLast(VmValue.IntVal(if (a >= b) 1L else 0L)) }
                40, 41, 42 -> {
                    val off = buf.getInt(frame.pc)
                    frame.pc += 4
                    val shouldJump = when (op) {
                        42 -> true
                        40 -> popInt() == 0L
                        else -> popInt() != 0L
                    }
                    if (shouldJump) frame.pc += off
                    if (frame.pc < fn.start || frame.pc >= fn.end) {
                        throw SharkVmException("Branch outside function bounds")
                    }
                }
                32 -> { // PRINT
                    output.append(popInt()).append('\n')
                }
                45 -> { // PUTC
                    val ch = popInt()
                    if (ch !in 0L..127L) throw SharkVmException("Character code outside ASCII 0..127")
                    output.append(ch.toInt().toChar())
                }
                46 -> { // CALL
                    val target = buf.getShort(frame.pc).toInt() and 0xFFFF
                    val argc = buf.getShort(frame.pc + 2).toInt() and 0xFFFF
                    frame.pc += 4
                    if (target == 0 || target >= fns.size) throw SharkVmException("Invalid function target")
                    val callee = fns[target]
                    if (argc != callee.arity) throw SharkVmException("Function arity mismatch")
                    if (frames.size >= MAX_CALL_DEPTH) throw SharkVmException("Call depth limit exceeded")
                    if (stack.size < argc) throw SharkVmException("Stack underflow")
                    val locals = Array<VmValue>(callee.locals) { VmValue.IntVal(0L) }
                    for (i in argc - 1 downTo 0) {
                        locals[i] = stack.removeLast()
                    }
                    frames.addLast(CallFrame(target, callee.start, stack.size, locals))
                    if (frames.size > peakFrames) peakFrames = frames.size
                }
                47 -> { // RET
                    if (frame.fid == 0) throw SharkVmException("RET from main")
                    if (stack.size != frame.base + 1) throw SharkVmException("Invalid return stack balance")
                    val retVal = popVal()
                    frames.removeLast()
                    stack.addLast(retVal)
                }
                51 -> throw SharkVmException("Function '${fn.name}' ended without return")
                52 -> popVal()
                48 -> { // NEW_ARRAY
                    val lenLong = popInt()
                    if (lenLong < 0L) throw SharkVmException("Negative array length")
                    val len = lenLong.toInt()
                    if (lenLong > MAX_ARRAY_LENGTH || heap.size >= MAX_ARRAYS || heapElements + len > MAX_HEAP_ELEMENTS) {
                        throw SharkVmException("Array heap limit exceeded")
                    }
                    val handle = nextHandle++
                    heap[handle] = LongArray(len)
                    heapElements += len
                    stack.addLast(VmValue.ArrayRef(handle))
                }
                49 -> { // LOAD_INDEX
                    val idx = popInt()
                    val ref = popVal()
                    if (ref !is VmValue.ArrayRef) throw SharkVmException("Expected array reference")
                    val arr = heap[ref.handle] ?: throw SharkVmException("Invalid array handle")
                    if (idx < 0L || idx >= arr.size) throw SharkVmException("Array index out of bounds: $idx")
                    stack.addLast(VmValue.IntVal(arr[idx.toInt()]))
                }
                50 -> { // STORE_INDEX
                    val value = popInt()
                    val idx = popInt()
                    val ref = popVal()
                    if (ref !is VmValue.ArrayRef) throw SharkVmException("Expected array reference")
                    val arr = heap[ref.handle] ?: throw SharkVmException("Invalid array handle")
                    if (idx < 0L || idx >= arr.size) throw SharkVmException("Array index out of bounds: $idx")
                    arr[idx.toInt()] = value
                }
                255 -> { // HALT
                    if (frame.fid != 0 || frames.size != 1 || stack.isNotEmpty() || frame.pc != fn.end) {
                        throw SharkVmException("Invalid final VM state")
                    }
                    val wallMs = (System.nanoTime() - startNs) / 1_000_000L
                    return VmExecutionResult(
                        stdout = output.toString(),
                        instructionsExecuted = steps,
                        stepLimit = maxSteps,
                        bytecode = binary,
                        disassembly = disasm,
                        sourceSha256 = sourceHash,
                        bytecodeSha256 = bytecodeHash,
                        peakFrames = peakFrames,
                        heapArrays = heap.size,
                        heapElements = heapElements,
                        wallMillis = wallMs
                    )
                }
                else -> throw SharkVmException("Unknown opcode: $op")
            }

            if (stack.size > MAX_OPERAND_STACK) {
                throw SharkVmException("Operand stack limit exceeded")
            }
        }
        throw SharkVmException("Missing HALT")
    }

    private fun le16(v: Int): ByteArray =
        ByteBuffer.allocate(2).order(ByteOrder.LITTLE_ENDIAN).putShort(v.toShort()).array()

    private fun le32(v: Int): ByteArray =
        ByteBuffer.allocate(4).order(ByteOrder.LITTLE_ENDIAN).putInt(v).array()

    private fun le64(v: Long): ByteArray =
        ByteBuffer.allocate(8).order(ByteOrder.LITTLE_ENDIAN).putLong(v).array()
}
