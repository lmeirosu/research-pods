//! Repository contract linter for Research Pods.
//!
//! Input is a schema-1 facts document produced by `tools/repository_facts.py`
//! from Git's file inventory, Python `tokenize` comments and `ast` imports.
//! This program owns the policy: product boundary, documentation and agent-plugin
//! surfaces, runtime dependency direction, optional-science isolation, import-time path
//! mutation, host-path leaks, version agreement and the comment budget.
//! It does not parse Python, judge style or assess scientific validity.

const std = @import("std");

const Import = struct { path: []const u8, line: u32, source: []const u8, target: []const u8, module_level: bool };
const Comment = struct { path: []const u8, line: u32, text: []const u8 };
const Location = struct { path: []const u8, line: u32 };
const Version = struct { path: []const u8, value: []const u8 };
const Facts = struct {
    schema_version: u32,
    files: []const []const u8,
    imports: []const Import,
    comments: []const Comment,
    path_mutations: []const Location,
    host_paths: []const Location,
    versions: []const Version,
};

const ordinary_comment_budget = 7;
const runtime_comment_budget = 2;
const runtime_prefix = "src/research_pods/";

const guides = [_][]const u8{
    "docs/architecture.md", "docs/development.md", "docs/getting-started.md", "docs/harness.md",
    "docs/observer.md",     "docs/practice.md",    "docs/records.md",         "docs/science.md",
    "docs/feature-map.md",  "docs/index.md",       "docs/user-guide.md",      "docs/troubleshooting.md",
    "docs/team-memory.md",  "docs/publishing.md",  "docs/privacy.md",
};
/// The reviewed brand artwork, the dashboard recording and their record; any other asset is unreviewed.
const brand_assets = [_][]const u8{
    "docs/assets/README.md",
    "docs/assets/research-pods-collaboration.gif",
    "docs/assets/research-pods-collaboration.mp4",
    "docs/assets/research-pods-poster.png",
    "docs/assets/research-pods-question-to-plan.png",
    "docs/assets/research-pods-evidence-to-decision.png",
    "docs/assets/research-pods-dashboard.mp4",
    "docs/assets/research-pods-dashboard.jpg",
    "docs/assets/research-pods-dashboard.html",
};
const decisions = [_][]const u8{
    "adrs/0001-product-boundary.md",              "adrs/0002-state-and-authority.md",
    "adrs/0003-scientific-revisions.md",          "adrs/0004-persistence-and-publication.md",
    "adrs/0005-files-and-processes.md",           "adrs/0006-scientific-contracts.md",
    "adrs/0007-verification-and-preservation.md", "adrs/0008-host-integration.md",
};
const required_files = [_][]const u8{
    "README.md",                                          "LICENSE",
    "AGENTS.md",                                          "CONTRIBUTING.md",
    "SECURITY.md",                                        "pyproject.toml",
    "MANIFEST.in",                                        "VERSION",
    ".github/workflows/verify.yml",                       "src/research_pods/__main__.py",
    "src/research_pods/cli/__init__.py",                  "src/research_pods/resources/VERSION",
    "src/research_pods/web/assets/index.html",            "src/research_pods/web/assets/THIRD-PARTY-LICENSES.txt",
    "verification/repository.zig",                        "tools/repository_facts.py",
    ".claude-plugin/marketplace.json",                    ".agents/plugins/marketplace.json",
    "plugins/research-pods/.claude-plugin/plugin.json",   "plugins/research-pods/.codex-plugin/plugin.json",
    "plugins/research-pods/skills/research-pod/SKILL.md",
};
const agent_prefixes = [_][]const u8{ ".agents/", ".claude-plugin/", ".codex-plugin/", ".claude/", ".codex/", "plugins/", "skills/" };
const agent_surfaces = [_][]const u8{
    ".agents/plugins/marketplace.json",
    ".agents/skills/research-pod",
    ".claude-plugin/marketplace.json",
    "plugins/research-pods/.claude-plugin/plugin.json",
    "plugins/research-pods/.codex-plugin/plugin.json",
    "plugins/research-pods/LICENSE",
    "plugins/research-pods/README.md",
    "plugins/research-pods/assets/icon.png",
    "plugins/research-pods/hooks/claude-hooks.json",
    "plugins/research-pods/hooks/claude-observe.sh",
    "plugins/research-pods/skills/research-pod/SKILL.md",
    "plugins/research-pods/skills/research-pod/references/harness.md",
    "plugins/research-pods/skills/research-pod/references/runtime.md",
    "plugins/research-pods-claude-directory/.claude-plugin/plugin.json",
    "plugins/research-pods-claude-directory/LICENSE",
    "plugins/research-pods-claude-directory/README.md",
    "plugins/research-pods-claude-directory/assets/icon.png",
    "plugins/research-pods-claude-directory/skills/research-pod/SKILL.md",
    "plugins/research-pods-claude-directory/skills/research-pod/references/harness.md",
    "plugins/research-pods-claude-directory/skills/research-pod/references/runtime.md",
};
const retired_prefixes = [_][]const u8{
    "archive/", "reviews/",       "releases/",              "framework/",
    ".venv/",   ".venv-science/", "node_modules/",          ".verification/",
    "build/",   "dist/",          "examples/science/runs/",
};
const retired_root_files = [_][]const u8{ "START.md", "INTEGRATION.md", "DECISIONS.md", "SESSION-HANDOVER.md", "verify.py" };
const private_segments = [_][]const u8{ ".env", "__pycache__", ".DS_Store", "HANDOFF.md", "SESSION-HANDOVER.md", "recorded" };
const science_libraries = [_][]const u8{ "numpy", "pandas", "scipy", "sklearn" };
const directive_prefixes = [_][]const u8{ "noqa", "type:", "ruff:", "pragma:", "fmt:", "Copyright", "SPDX-", "Licensed" };

fn starts(value: []const u8, prefix: []const u8) bool {
    return std.mem.startsWith(u8, value, prefix);
}

fn equal(a: []const u8, b: []const u8) bool {
    return std.mem.eql(u8, a, b);
}

fn member(list: []const []const u8, value: []const u8) bool {
    for (list) |item| if (equal(item, value)) return true;
    return false;
}

fn head(name: []const u8) []const u8 {
    return name[0 .. std.mem.indexOfScalar(u8, name, '.') orelse name.len];
}

fn domain(module: []const u8) []const u8 {
    const prefix = "research_pods.";
    if (!starts(module, prefix)) return "";
    return head(module[prefix.len..]);
}

/// Whether `source` (a runtime module) may import `target`.
fn allowed(source: []const u8, target: []const u8) bool {
    if (equal(head(target), "tools") or starts(target, "pods_dashboard")) return false;
    if (member(&science_libraries, head(target))) {
        return equal(domain(source), "science") or equal(source, "research_pods.cli.science");
    }
    if (!equal(head(target), "research_pods")) return true;
    const from = domain(source);
    const to = domain(target);
    if (to.len == 0 or starts(to, "_") or equal(to, "resources") or equal(from, to)) return true;
    if (equal(from, "cli") or equal(from, "__main__")) return true;
    if (equal(source, "research_pods.harness.cli") or equal(source, "research_pods.harness.__main__")) return equal(to, "pod") or equal(to, "cli");
    if (equal(from, "web")) return !equal(to, "cli") and !equal(to, "science");
    if (equal(from, "research") or equal(from, "harness") or equal(from, "observer")) return equal(to, "pod");
    return false;
}

/// Whether a repository path belongs outside the product tree.
fn retired(path: []const u8) bool {
    if (path.len == 0 or path[0] == '/' or std.mem.indexOf(u8, path, "..") != null) return true;
    for (retired_prefixes) |prefix| if (starts(path, prefix)) return true;
    if (member(&retired_root_files, path)) return true;
    var segments = std.mem.splitScalar(u8, path, '/');
    while (segments.next()) |part| {
        if (member(&private_segments, part) or starts(part, ".env.")) return true;
    }
    return std.mem.endsWith(u8, path, ".pyc");
}

fn unexpected_surface(path: []const u8) bool {
    if (starts(path, "docs/")) return !member(&guides, path) and !member(&brand_assets, path);
    if (starts(path, "adrs/")) return !member(&decisions, path);
    return false;
}

/// Host plugin, catalog, settings and skill paths beyond the reviewed set, such as other hooks or MCP.
fn unexpected_agent_surface(path: []const u8) bool {
    for (agent_prefixes) |prefix| if (starts(path, prefix)) return !member(&agent_surfaces, path);
    return false;
}

/// Shebangs, encodings, tool directives and legal notices are not ordinary comments.
fn directive(comment: Comment) bool {
    if (comment.line == 1 and starts(comment.text, "#!")) return true;
    if (comment.line <= 2 and (std.mem.indexOf(u8, comment.text, "coding:") != null or std.mem.indexOf(u8, comment.text, "coding=") != null)) return true;
    const body = std.mem.trimStart(u8, comment.text[@min(comment.text.len, 1)..], " ");
    for (directive_prefixes) |prefix| if (starts(body, prefix)) return true;
    return false;
}

const Report = struct {
    writer: *std.Io.Writer,
    errors: usize = 0,

    fn fail(self: *Report, comptime format: []const u8, args: anytype) !void {
        try self.writer.print(format ++ "\n", args);
        self.errors += 1;
    }
};

fn assess(facts: Facts, writer: *std.Io.Writer) !usize {
    var report = Report{ .writer = writer };
    if (facts.schema_version != 1 or facts.files.len == 0) try report.fail("facts: expected a nonempty schema 1 inventory", .{});
    for (facts.files) |path| {
        if (retired(path)) try report.fail("product boundary: {s}", .{path});
        if (unexpected_surface(path)) try report.fail("documentation surface: {s} is not a maintained guide, reviewed brand asset or ADR", .{path});
        if (unexpected_agent_surface(path)) try report.fail("agent surface: {s} is not a reviewed plugin, catalog or skill file", .{path});
    }
    for (required_files) |path| if (!member(facts.files, path)) try report.fail("required product file: {s}", .{path});
    for (guides) |path| if (!member(facts.files, path)) try report.fail("required guide: {s}", .{path});
    for (brand_assets) |path| if (!member(facts.files, path)) try report.fail("required brand asset: {s}", .{path});
    for (decisions) |path| if (!member(facts.files, path)) try report.fail("required decision record: {s}", .{path});
    for (facts.imports) |edge| {
        if (!allowed(edge.source, edge.target)) try report.fail("dependency direction: {s}:{d} {s} -> {s}", .{ edge.path, edge.line, edge.source, edge.target });
    }
    for (facts.path_mutations) |where| try report.fail("import-time sys.path mutation: {s}:{d}", .{ where.path, where.line });
    for (facts.host_paths) |where| try report.fail("host-specific absolute path: {s}:{d}", .{ where.path, where.line });
    if (facts.versions.len < 2) {
        try report.fail("version sources: expected canonical VERSION and at least one synchronized copy", .{});
    } else {
        const canonical = facts.versions[0];
        if (!equal(canonical.path, "VERSION") or canonical.value.len == 0) try report.fail("version sources: canonical VERSION missing or empty", .{});
        for (facts.versions[1..]) |copy| {
            if (!equal(copy.value, canonical.value)) try report.fail("version disagreement: {s} has '{s}', VERSION has '{s}'", .{ copy.path, copy.value, canonical.value });
        }
    }
    var ordinary: usize = 0;
    var runtime: usize = 0;
    for (facts.comments) |comment| {
        if (directive(comment)) continue;
        ordinary += 1;
        if (starts(comment.path, runtime_prefix)) runtime += 1;
    }
    if (ordinary > ordinary_comment_budget or runtime > runtime_comment_budget) {
        try report.fail("comment budget: product {d}/{d}, runtime {d}/{d}", .{ ordinary, ordinary_comment_budget, runtime, runtime_comment_budget });
        for (facts.comments) |comment| {
            if (!directive(comment)) try writer.print("  ordinary comment: {s}:{d}\n", .{ comment.path, comment.line });
        }
    }
    return report.errors;
}

pub fn main(init: std.process.Init) !void {
    const allocator = init.arena.allocator();
    const args = try init.minimal.args.toSlice(allocator);
    if (args.len != 2) return error.ExpectedFactsPath;
    const bytes = try std.Io.Dir.cwd().readFileAlloc(init.io, args[1], allocator, .limited(64 * 1024 * 1024));
    const facts = try std.json.parseFromSlice(Facts, allocator, bytes, .{ .ignore_unknown_fields = false });
    var buffer: [4096]u8 = undefined;
    var output = std.Io.File.Writer.init(.stdout(), init.io, &buffer);
    const errors = try assess(facts.value, &output.interface);
    try output.interface.print("Repository contracts: {d} violation(s)\n", .{errors});
    try output.interface.flush();
    if (errors != 0) std.process.exit(1);
}

test "domain boundaries keep adapters and optional science out of the core" {
    try std.testing.expect(allowed("research_pods.research.ledger", "research_pods.pod.registry"));
    try std.testing.expect(allowed("research_pods.pod.registry", "research_pods._json"));
    try std.testing.expect(allowed("research_pods.cli.pod", "research_pods.pod.registry"));
    try std.testing.expect(allowed("research_pods.science.paired", "numpy"));
    try std.testing.expect(allowed("research_pods.cli.science", "pandas"));
    try std.testing.expect(!allowed("research_pods.pod.runner", "research_pods.web.server"));
    try std.testing.expect(!allowed("research_pods.pod.runner", "research_pods.cli.pod"));
    try std.testing.expect(!allowed("research_pods.harness.execution", "tools.pod_dashboard"));
    try std.testing.expect(!allowed("research_pods.harness.execution", "tools"));
    try std.testing.expect(!allowed("research_pods.science.paired", "research_pods.research.ledger"));
    try std.testing.expect(!allowed("research_pods.research.reading", "research_pods.science"));
    try std.testing.expect(!allowed("research_pods.web.server", "research_pods.science.paired"));
    try std.testing.expect(!allowed("research_pods.pod.registry", "pandas"));
    try std.testing.expect(!allowed("research_pods.harness.cli", "research_pods.web.server"));
    try std.testing.expect(allowed("research_pods.toolsmith", "toolsmith"));
}

test "private evidence, caches and retired surfaces stay outside the product" {
    try std.testing.expect(retired("reviews/run/VALIDATOR.md"));
    try std.testing.expect(retired("examples/task/.env.local"));
    try std.testing.expect(retired("SESSION-HANDOVER.md"));
    try std.testing.expect(retired("examples/live-inquiries/recorded/NOTE.md.txt"));
    try std.testing.expect(retired("src/research_pods/__pycache__/x.cpython-312.pyc"));
    try std.testing.expect(retired("framework/RULEBOOK.md"));
    try std.testing.expect(retired("../outside.md"));
    try std.testing.expect(!retired("docs/records.md"));
    try std.testing.expect(!retired("src/research_pods/harness/core.py"));
    try std.testing.expect(!retired("tests/test_environment.py"));
    try std.testing.expect(unexpected_surface("docs/VERIFICATION.md"));
    try std.testing.expect(unexpected_surface("docs/drawings/old.svg"));
    try std.testing.expect(!unexpected_surface("docs/feature-map.md"));
    try std.testing.expect(!unexpected_surface("README.md"));
}

test "documentation admits exactly the maintained guides and reviewed brand assets" {
    try std.testing.expect(!unexpected_surface("docs/index.md"));
    try std.testing.expect(!unexpected_surface("docs/user-guide.md"));
    try std.testing.expect(!unexpected_surface("docs/troubleshooting.md"));
    try std.testing.expect(!unexpected_surface("docs/team-memory.md"));
    try std.testing.expect(!unexpected_surface("docs/assets/README.md"));
    try std.testing.expect(!unexpected_surface("docs/assets/research-pods-collaboration.gif"));
    try std.testing.expect(!unexpected_surface("docs/assets/research-pods-evidence-to-decision.png"));
    try std.testing.expect(!unexpected_surface("docs/assets/research-pods-dashboard.mp4"));
    try std.testing.expect(unexpected_surface("docs/assets/research-pods-dashboard.gif"));
    try std.testing.expect(unexpected_surface("docs/assets/research-pods-team.png"));
    try std.testing.expect(unexpected_surface("docs/assets/research-pods-poster.svg"));
    try std.testing.expect(unexpected_surface("docs/assets/render_hive.swift"));
    try std.testing.expect(unexpected_surface("docs/assets/hooks/hooks.json"));
    try std.testing.expect(unexpected_surface("docs/assets/"));
    try std.testing.expect(unexpected_surface("docs/assets/README.md/x.png"));
    try std.testing.expect(unexpected_surface("docs/user-guide/HANDOFF.md"));
    try std.testing.expect(unexpected_surface("docs/research-pods-poster.png"));
    try std.testing.expect(unexpected_surface("docs/drawings/research-pods-poster.png"));
    try std.testing.expect(unexpected_surface("docs/guide.md"));
    try std.testing.expect(unexpected_surface("docs/handover.md"));
}

test "agent plugins expose only the reviewed catalogs, manifests, Claude hooks and portable skill" {
    try std.testing.expect(!unexpected_agent_surface("plugins/research-pods/.codex-plugin/plugin.json"));
    try std.testing.expect(!unexpected_agent_surface("plugins/research-pods/hooks/claude-hooks.json"));
    try std.testing.expect(!unexpected_agent_surface("plugins/research-pods/hooks/claude-observe.sh"));
    try std.testing.expect(unexpected_agent_surface("plugins/research-pods/hooks/other.sh"));
    try std.testing.expect(!unexpected_agent_surface("plugins/research-pods/skills/research-pod/references/runtime.md"));
    try std.testing.expect(!unexpected_agent_surface(".agents/skills/research-pod"));
    try std.testing.expect(!unexpected_agent_surface("tools/plugin_bundle.py"));
    try std.testing.expect(unexpected_agent_surface("plugins/research-pods/hooks/hooks.json"));
    try std.testing.expect(unexpected_agent_surface("plugins/research-pods/.mcp.json"));
    try std.testing.expect(unexpected_agent_surface("plugins/other/.claude-plugin/plugin.json"));
    try std.testing.expect(unexpected_agent_surface("skills/research-pod/SKILL.md"));
    try std.testing.expect(unexpected_agent_surface(".claude/settings.json"));
    try std.testing.expect(unexpected_agent_surface(".codex/config.toml"));
}

test "directives and notices are separate from ordinary comments" {
    try std.testing.expect(directive(.{ .path = "a.py", .line = 1, .text = "#!/usr/bin/env python3" }));
    try std.testing.expect(!directive(.{ .path = "a.py", .line = 4, .text = "#!/usr/bin/env python3" }));
    try std.testing.expect(directive(.{ .path = "a.py", .line = 2, .text = "# -*- coding: utf-8 -*-" }));
    try std.testing.expect(directive(.{ .path = "a.py", .line = 9, .text = "# noqa: E402" }));
    try std.testing.expect(directive(.{ .path = "a.py", .line = 9, .text = "# SPDX-License-Identifier: MIT" }));
    try std.testing.expect(!directive(.{ .path = "a.py", .line = 9, .text = "# Explain the calculation" }));
    try std.testing.expect(!directive(.{ .path = "a.py", .line = 9, .text = "#" }));
}
