"""A small AVM2 disassembler, for the tools that read the code of a Flash client.

    from avm2 import abc_blocks, disassemble
    for abc_bytes in abc_blocks("client.swf"):
        abc = Abc(abc_bytes)
        for body in abc.bodies:
            for offset, op, args in disassemble(abc_bytes, abc, body): ...

Operands are resolved: strings, multiname names (None for runtime names), integers, branch
targets (offsets in the method). python tools/avm2.py <swf> <text> prints the methods that use
the string or the name `text`.
"""
import struct
import sys

from patch_client_isles import class_methods
from patch_client_lands import Abc, Reader, read_swf, tags, u30_bytes

# opcode: (name, operand kinds)  u=u30 (generic), s=string idx, m=multiname idx, b=u8, j=s24, i=int idx, d=double idx
OPS = {
	0x02: ("nop", ""), 0x03: ("throw", ""), 0x04: ("getsuper", "m"), 0x05: ("setsuper", "m"), 0x08: ("kill", "u"),
	0x09: ("label", ""), 0x0C: ("ifnlt", "j"), 0x0D: ("ifnle", "j"), 0x0E: ("ifngt", "j"), 0x0F: ("ifnge", "j"),
	0x10: ("jump", "j"), 0x11: ("iftrue", "j"), 0x12: ("iffalse", "j"), 0x13: ("ifeq", "j"), 0x14: ("ifne", "j"),
	0x15: ("iflt", "j"), 0x16: ("ifle", "j"), 0x17: ("ifgt", "j"), 0x18: ("ifge", "j"), 0x19: ("ifstricteq", "j"),
	0x1A: ("ifstrictne", "j"), 0x1B: ("lookupswitch", "L"), 0x1C: ("pushwith", ""), 0x1D: ("popscope", ""),
	0x1E: ("nextname", ""), 0x1F: ("hasnext", ""), 0x20: ("pushnull", ""), 0x21: ("pushundefined", ""),
	0x23: ("nextvalue", ""), 0x24: ("pushbyte", "b"), 0x25: ("pushshort", "u"), 0x26: ("pushtrue", ""),
	0x27: ("pushfalse", ""), 0x28: ("pushnan", ""), 0x29: ("pop", ""), 0x2A: ("dup", ""), 0x2B: ("swap", ""),
	0x2C: ("pushstring", "s"), 0x2D: ("pushint", "i"), 0x2E: ("pushuint", "u"), 0x2F: ("pushdouble", "d"),
	0x30: ("pushscope", ""), 0x31: ("pushnamespace", "u"), 0x32: ("hasnext2", "uu"), 0x40: ("newfunction", "u"),
	0x41: ("call", "u"), 0x42: ("construct", "u"), 0x43: ("callmethod", "uu"), 0x44: ("callstatic", "uu"),
	0x45: ("callsuper", "mu"), 0x46: ("callproperty", "mu"), 0x47: ("returnvoid", ""), 0x48: ("returnvalue", ""),
	0x49: ("constructsuper", "u"), 0x4A: ("constructprop", "mu"), 0x4C: ("callproplex", "mu"),
	0x4E: ("callsupervoid", "mu"), 0x4F: ("callpropvoid", "mu"), 0x53: ("applytype", "u"), 0x55: ("newobject", "u"),
	0x56: ("newarray", "u"), 0x57: ("newactivation", ""), 0x58: ("newclass", "u"), 0x59: ("getdescendants", "m"),
	0x5A: ("newcatch", "u"), 0x5D: ("findpropstrict", "m"), 0x5E: ("findproperty", "m"), 0x5F: ("finddef", "m"),
	0x60: ("getlex", "m"), 0x61: ("setproperty", "m"), 0x62: ("getlocal", "u"), 0x63: ("setlocal", "u"),
	0x64: ("getglobalscope", ""), 0x65: ("getscopeobject", "b"), 0x66: ("getproperty", "m"), 0x68: ("initproperty", "m"),
	0x6A: ("deleteproperty", "m"), 0x6C: ("getslot", "u"), 0x6D: ("setslot", "u"), 0x6E: ("getglobalslot", "u"),
	0x6F: ("setglobalslot", "u"), 0x70: ("convert_s", ""), 0x71: ("esc_xelem", ""), 0x72: ("esc_xattr", ""),
	0x73: ("convert_i", ""), 0x74: ("convert_u", ""), 0x75: ("convert_d", ""), 0x76: ("convert_b", ""),
	0x77: ("convert_o", ""), 0x78: ("checkfilter", ""), 0x80: ("coerce", "m"), 0x82: ("coerce_a", ""),
	0x85: ("coerce_s", ""), 0x86: ("astype", "m"), 0x87: ("astypelate", ""), 0x90: ("negate", ""),
	0x91: ("increment", ""), 0x92: ("inclocal", "u"), 0x93: ("decrement", ""), 0x94: ("declocal", "u"),
	0x95: ("typeof", ""), 0x96: ("not", ""), 0x97: ("bitnot", ""), 0xA0: ("add", ""), 0xA1: ("subtract", ""),
	0xA2: ("multiply", ""), 0xA3: ("divide", ""), 0xA4: ("modulo", ""), 0xA5: ("lshift", ""), 0xA6: ("rshift", ""),
	0xA7: ("urshift", ""), 0xA8: ("bitand", ""), 0xA9: ("bitor", ""), 0xAA: ("bitxor", ""), 0xAB: ("equals", ""),
	0xAC: ("strictequals", ""), 0xAD: ("lessthan", ""), 0xAE: ("lessequals", ""), 0xAF: ("greaterthan", ""),
	0xB0: ("greaterequals", ""), 0xB1: ("instanceof", ""), 0xB2: ("istype", "m"), 0xB3: ("istypelate", ""),
	0xB4: ("in", ""), 0xC0: ("increment_i", ""), 0xC1: ("decrement_i", ""), 0xC2: ("inclocal_i", "u"),
	0xC3: ("declocal_i", "u"), 0xC4: ("negate_i", ""), 0xC5: ("add_i", ""), 0xC6: ("subtract_i", ""),
	0xC7: ("multiply_i", ""), 0xD0: ("getlocal0", ""), 0xD1: ("getlocal1", ""), 0xD2: ("getlocal2", ""),
	0xD3: ("getlocal3", ""), 0xD4: ("setlocal0", ""), 0xD5: ("setlocal1", ""), 0xD6: ("setlocal2", ""),
	0xD7: ("setlocal3", ""), 0xEF: ("debug", "bubu"), 0xF0: ("debugline", "u"), 0xF1: ("debugfile", "s"),
}


def ints(abc):
	r = Reader(abc, 4)
	out = [0]
	for _ in range(max(0, r.u30() - 1)):
		v = r.u30()
		if v & 0x80000000:
			v -= 1 << 32
		out.append(v)
	return out


def disassemble(abcb, abc, body, ints_=None):
	"""[(offset, opcode name, [operands])] of a method body of Abc(abcb).bodies."""
	ints_ = ints_ if ints_ is not None else ints(abcb)
	code_start, code_len = body[7], body[8]
	r = Reader(abcb, code_start)
	end = code_start + code_len
	lines = []
	while r.pos < end:
		at = r.pos - code_start
		op = r.u8()
		name, kinds = OPS.get(op, (f"op_{op:#x}", ""))
		args = []
		for k in kinds:
			if k == "u":
				args.append(str(r.u30()))
			elif k == "s":
				args.append(abc.strings[r.u30()])
			elif k == "m":
				i = r.u30(); args.append(str(abc.names[i]) if i < len(abc.names) else f"m{i}")
			elif k == "b":
				args.append(str(r.u8()))
			elif k == "j":
				args.append(f"->{r.s24() + r.pos - code_start}")
			elif k == "i":
				args.append(str(ints_[r.u30()]))
			elif k == "d":
				args.append("d" + str(r.u30()))
			elif k == "L":
				base = at
				default = r.s24()
				n = r.u30()
				offs = [r.s24() for _ in range(n + 1)]
				args.append(f"default->{base + default} cases={[base + o for o in offs]}")
		lines.append((at, name, args))
	return lines


def abc_blocks(path):
	ver, body = read_swf(path)
	for code, _, s, e in tags(body):
		if code == 82:
			p = body[s:e]
			flags = struct.unpack_from("<I", p)[0]
			z = p.index(b"\0", 4)
			yield p[z + 1:]
		elif code == 72:
			yield body[s:e]


def method_names(abcb):
	"""{method index: "Class.method"} of the instance methods."""
	return {m: f"{c}.{t}" for (c, t), m in class_methods(abcb).items()}


def main(argv):
	path, text = argv[0], argv[1]
	for abcb in abc_blocks(path):
		abc = Abc(abcb)
		ints_ = ints(abcb)
		names = method_names(abcb)
		for body in abc.bodies:
			code = disassemble(abcb, abc, body, ints_)
			if any(text in args for _, _, args in code):
				print(f"=== method {body[2]} {names.get(body[2], '?')}")
				for at, op, args in code:
					print(f"{at:6d} {op} {' '.join(map(str, args))}")


if __name__ == "__main__":
	main(sys.argv[1:])
