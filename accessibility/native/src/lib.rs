use accesskit::{
    Action, ActionData, ActionHandler, ActionRequest, ActivationHandler, DeactivationHandler, Node,
    NodeId, Rect, Role, TextPosition, TextSelection, Toggled, Tree, TreeId, TreeUpdate,
};
use accesskit_unix::Adapter;
use std::cell::RefCell;
use std::collections::{HashMap, VecDeque};
use std::ffi::{CStr, c_char, c_void};
use std::sync::{Arc, Mutex};

const WINDOW: NodeId = NodeId(0);

thread_local! {
    static SESSION: RefCell<Option<Session>> = const { RefCell::new(None) };
}

// SDL_Event is a 128-byte union. Its SDL_UserEvent member places the event
// and window identifiers at byte offsets 0 and 16.
#[repr(C, align(8))]
struct SdlEvent {
    words: [u32; 32],
}

#[link(name = "SDL3")]
unsafe extern "C" {
    fn SDL_PushEvent(event: *mut SdlEvent) -> bool;
    fn SDL_GetWindowFromID(window_id: u32) -> *mut c_void;
    fn SDL_GetWindowPosition(window: *mut c_void, x: *mut i32, y: *mut i32) -> bool;
    fn SDL_GetWindowBordersSize(
        window: *mut c_void,
        top: *mut i32,
        left: *mut i32,
        bottom: *mut i32,
        right: *mut i32,
    ) -> bool;
}

struct Draft {
    update: TreeUpdate,
    indices: HashMap<NodeId, usize>,
}

impl Draft {
    fn new(title: String, width: i32, height: i32, focus: i32) -> Self {
        let mut tree = Tree::new(WINDOW);
        tree.toolkit_name = Some("RVE".into());
        tree.toolkit_version = Some(env!("CARGO_PKG_VERSION").into());
        let mut root = Node::new(Role::Window);
        root.set_label(title);
        root.set_bounds(bounds(0, 0, width, height));
        Self {
            update: TreeUpdate {
                nodes: vec![(WINDOW, root)],
                tree: Some(tree),
                tree_id: TreeId::ROOT,
                focus: NodeId(focus as u64),
            },
            indices: HashMap::from([(WINDOW, 0)]),
        }
    }

    fn add(&mut self, id: NodeId, parent: NodeId, node: Node) -> bool {
        let Some(&parent_index) = self.indices.get(&parent) else {
            return false;
        };
        if self.indices.contains_key(&id) {
            return false;
        }
        self.update.nodes[parent_index].1.push_child(id);
        self.indices.insert(id, self.update.nodes.len());
        self.update.nodes.push((id, node));
        true
    }

    fn finish(mut self) -> TreeUpdate {
        match self.indices.get(&self.update.focus) {
            Some(&index) if !self.update.nodes[index].1.is_hidden() => {}
            _ => self.update.focus = WINDOW,
        }
        self.update
    }
}

fn bounds(x: i32, y: i32, width: i32, height: i32) -> Rect {
    let (x, y) = (f64::from(x), f64::from(y));
    Rect::new(
        x,
        y,
        x + f64::from(width.max(0)),
        y + f64::from(height.max(0)),
    )
}

#[derive(Debug, PartialEq, Eq)]
struct Intent {
    kind: i32,
    id: i32,
    number: i32,
    end: i32,
}

impl Intent {
    fn from_request(request: ActionRequest) -> Option<Self> {
        if request.target_tree != TreeId::ROOT {
            return None;
        }
        let id = i32::try_from(request.target_node.0)
            .ok()
            .filter(|id| *id > 0)?;
        let mut end = 0;
        let (kind, number) = match request.action {
            Action::Click => (1, 0),
            Action::Focus => (2, 0),
            Action::SetValue => {
                let value = match request.data? {
                    ActionData::NumericValue(value) => value,
                    ActionData::Value(value) => value.parse().ok()?,
                    _ => return None,
                };
                if !value.is_finite() {
                    return None;
                }
                (3, value.round() as i32)
            }
            Action::SetTextSelection => {
                let ActionData::SetTextSelection(selection) = request.data? else {
                    return None;
                };
                let expected_run = NodeId((1_u64 << 63) | id as u64);
                if selection.anchor.node != expected_run || selection.focus.node != expected_run {
                    return None;
                }
                end = i32::try_from(selection.focus.character_index).ok()?;
                (4, i32::try_from(selection.anchor.character_index).ok()?)
            }
            _ => return None,
        };
        Some(Self {
            kind,
            id,
            number,
            end,
        })
    }
}

struct Actions {
    accepting: bool,
    pending: VecDeque<Intent>,
}

struct Shared {
    snapshot: Mutex<Option<TreeUpdate>>,
    actions: Mutex<Actions>,
    event_type: u32,
    window_id: u32,
}

struct Handler(Arc<Shared>);

impl ActivationHandler for Handler {
    fn request_initial_tree(&mut self) -> Option<TreeUpdate> {
        self.0.snapshot.lock().ok()?.clone()
    }
}

impl ActionHandler for Handler {
    fn do_action(&mut self, request: ActionRequest) {
        let Some(action) = Intent::from_request(request) else {
            return;
        };
        let Ok(mut actions) = self.0.actions.lock() else {
            return;
        };
        if !actions.accepting {
            return;
        }
        let mut event = SdlEvent { words: [0; 32] };
        event.words[0] = self.0.event_type;
        event.words[4] = self.0.window_id;
        actions.pending.push_back(action);
        // SDL_PushEvent copies the union while the application is waiting.
        if !unsafe { SDL_PushEvent(&mut event) } {
            actions.pending.pop_back();
        }
    }
}

impl DeactivationHandler for Handler {
    fn deactivate_accessibility(&mut self) {}
}

struct Session {
    adapter: Adapter,
    shared: Arc<Shared>,
    draft: Option<Draft>,
    window: Option<(i32, i32, bool)>,
}

impl Drop for Session {
    fn drop(&mut self) {
        if let Ok(mut actions) = self.shared.actions.lock() {
            actions.accepting = false;
            actions.pending.clear();
        }
        if let Ok(mut snapshot) = self.shared.snapshot.lock() {
            *snapshot = None;
        }
    }
}

fn with_session(job: impl FnOnce(&mut Session) -> bool) -> i32 {
    SESSION.with(|slot| i32::from(slot.borrow_mut().as_mut().is_some_and(job)))
}

fn window_bounds(window_id: u32, width: i32, height: i32) -> Option<(Rect, Rect)> {
    let window = unsafe { SDL_GetWindowFromID(window_id) };
    if window.is_null() {
        return None;
    }
    let (mut x, mut y) = (0, 0);
    if !unsafe { SDL_GetWindowPosition(window, &mut x, &mut y) } {
        return None;
    }
    let (mut top, mut left, mut bottom, mut right) = (0, 0, 0, 0);
    unsafe { SDL_GetWindowBordersSize(window, &mut top, &mut left, &mut bottom, &mut right) };
    let inner = bounds(x, y, width, height);
    let outer = Rect::new(
        inner.x0 - f64::from(left),
        inner.y0 - f64::from(top),
        inner.x1 + f64::from(right),
        inner.y1 + f64::from(bottom),
    );
    Some((outer, inner))
}

// Callers lend a NUL-terminated UTF-8 string for the duration of each FFI call.
unsafe fn copy_string(value: *const c_char) -> Option<String> {
    if value.is_null() {
        None
    } else {
        Some(
            unsafe { CStr::from_ptr(value) }
                .to_string_lossy()
                .into_owned(),
        )
    }
}

#[unsafe(no_mangle)]
pub extern "C" fn rve_a11y_open(_title: *const c_char, wake_type: i32, window_id: i32) -> i32 {
    if !(0x8000..0xffff).contains(&wake_type) || window_id == 0 {
        return 0;
    }
    SESSION.with(|slot| {
        let mut slot = slot.borrow_mut();
        if slot.is_some() {
            return 0;
        }
        let shared = Arc::new(Shared {
            snapshot: Mutex::new(None),
            actions: Mutex::new(Actions {
                accepting: true,
                pending: VecDeque::new(),
            }),
            event_type: wake_type as u32,
            window_id: window_id as u32,
        });
        let adapter = Adapter::new(
            Handler(Arc::clone(&shared)),
            Handler(Arc::clone(&shared)),
            Handler(Arc::clone(&shared)),
        );
        *slot = Some(Session {
            adapter,
            shared,
            draft: None,
            window: None,
        });
        1
    })
}

/// # Safety
/// A non-null title must point to a valid NUL-terminated string.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn rve_a11y_begin(
    title: *const c_char,
    focus: i32,
    width: i32,
    height: i32,
    window_focused: i32,
) -> i32 {
    with_session(|session| {
        let title = unsafe { copy_string(title) }.unwrap_or_else(|| "RVE".into());
        session.draft = Some(Draft::new(title, width, height, focus));
        session.window = Some((width, height, window_focused != 0));
        true
    })
}

fn create_node(
    role: i32,
    area: Rect,
    name: Option<String>,
    value: Option<String>,
    minimum: i32,
    maximum: i32,
    number: i32,
) -> Node {
    let role = match role {
        5 => Role::Group,
        6 => Role::Heading,
        7 | 8 | 12 => Role::Label,
        9 => Role::Button,
        10 => Role::TextInput,
        11 => Role::Slider,
        14 => Role::CheckBox,
        15 => Role::Switch,
        _ => Role::GenericContainer,
    };
    let mut node = Node::new(role);
    node.set_bounds(area);
    if area.x1 <= area.x0 || area.y1 <= area.y0 {
        node.set_hidden();
    }
    if let Some(name) = name.filter(|name| !name.is_empty()) {
        node.set_label(name);
    }
    match role {
        Role::Heading => node.set_level(1),
        Role::Button => {
            node.add_action(Action::Focus);
            node.add_action(Action::Click);
        }
        Role::CheckBox | Role::Switch => {
            node.add_action(Action::Focus);
            node.add_action(Action::Click);
            node.set_toggled(Toggled::from(number != 0));
        }
        Role::TextInput => {
            node.add_action(Action::Focus);
            node.add_action(Action::SetTextSelection);
            if let Some(value) = value {
                node.set_value(value);
            }
        }
        Role::Slider => {
            node.add_action(Action::Focus);
            node.add_action(Action::SetValue);
            node.set_min_numeric_value(f64::from(minimum));
            node.set_max_numeric_value(f64::from(maximum));
            node.set_numeric_value(f64::from(number));
            node.set_numeric_value_step(1.0);
        }
        Role::Label if node.label().is_none() => {
            if let Some(value) = value {
                node.set_label(value);
            }
        }
        _ => {}
    }
    node
}

/// # Safety
/// The non-null name and value pointers must point to NUL-terminated strings.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn rve_a11y_node(
    id: i32,
    parent: i32,
    role: i32,
    x: i32,
    y: i32,
    width: i32,
    height: i32,
    name: *const c_char,
    value: *const c_char,
    minimum: i32,
    maximum: i32,
    number: i32,
) -> i32 {
    if id <= 0 || parent < 0 {
        return 0;
    }
    with_session(|session| {
        let Some(draft) = session.draft.as_mut() else {
            return false;
        };
        let node = create_node(
            role,
            bounds(x, y, width, height),
            unsafe { copy_string(name) },
            unsafe { copy_string(value) },
            minimum,
            maximum,
            number,
        );
        draft.add(NodeId(id as u64), NodeId(parent as u64), node)
    })
}

/// Adds the text run and focused selection for an input in the draft tree.
/// Offsets are UTF-8 bytes and must lie on character boundaries.
#[unsafe(no_mangle)]
pub extern "C" fn rve_a11y_text_selection(id: i32, anchor: i32, focus: i32) -> i32 {
    with_session(|session| {
        let Some(draft) = session.draft.as_mut() else {
            return false;
        };
        let Some(&index) = draft.indices.get(&NodeId(id as u64)) else {
            return false;
        };
        let Some(text) = draft.update.nodes[index].1.value().map(str::to_owned) else {
            return false;
        };
        let Ok(anchor) = usize::try_from(anchor) else {
            return false;
        };
        let Ok(focus) = usize::try_from(focus) else {
            return false;
        };
        if anchor > text.len()
            || focus > text.len()
            || !text.is_char_boundary(anchor)
            || !text.is_char_boundary(focus)
        {
            return false;
        }
        let run_id = NodeId((1_u64 << 63) | id as u64);
        let selection = TextSelection {
            anchor: TextPosition {
                node: run_id,
                character_index: text[..anchor].chars().count(),
            },
            focus: TextPosition {
                node: run_id,
                character_index: text[..focus].chars().count(),
            },
        };
        let mut run = Node::new(Role::TextRun);
        run.set_value(text.clone());
        run.set_character_lengths(text.chars().map(|c| c.len_utf8() as u8).collect::<Vec<_>>());
        draft.update.nodes[index].1.set_text_selection(selection);
        draft.add(run_id, NodeId(id as u64), run)
    })
}

#[unsafe(no_mangle)]
pub extern "C" fn rve_a11y_publish() -> i32 {
    with_session(|session| {
        let (Some(draft), Some((width, height, focused))) = (session.draft.take(), session.window)
        else {
            return false;
        };
        let update = draft.finish();
        let Ok(mut snapshot) = session.shared.snapshot.lock() else {
            return false;
        };
        let changed = snapshot.as_ref() != Some(&update);
        if changed {
            *snapshot = Some(update.clone());
        }
        drop(snapshot);
        if let Some((outer, inner)) = window_bounds(session.shared.window_id, width, height) {
            session.adapter.set_root_window_bounds(outer, inner);
        }
        if changed {
            session.adapter.update_if_active(move || update);
        }
        session.adapter.update_window_focus_state(focused);
        true
    })
}

/// # Safety
/// Both non-null output pointers must be aligned, writable int destinations.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn rve_a11y_next_action(id: *mut i32, value: *mut i32, end: *mut i32) -> i32 {
    if id.is_null() || value.is_null() || end.is_null() {
        return 0;
    }
    SESSION.with(|slot| {
        let slot = slot.borrow();
        let Some(session) = slot.as_ref() else {
            return 0;
        };
        let Ok(mut actions) = session.shared.actions.lock() else {
            return 0;
        };
        let Some(intent) = actions.pending.pop_front() else {
            return 0;
        };
        unsafe {
            *id = intent.id;
            *value = intent.number;
            *end = intent.end;
        }
        intent.kind
    })
}

#[unsafe(no_mangle)]
pub extern "C" fn rve_a11y_close() -> i32 {
    SESSION.with(|slot| i32::from(slot.borrow_mut().take().is_some()))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn builds_focused_tree_with_local_bounds() {
        let area = bounds(15, 21, 31, 42);
        let mut draft = Draft::new("Order estimate".into(), 700, 410, 2);
        let group = create_node(5, area, None, None, 0, 0, 0);
        let slider = create_node(11, area, Some("Quantity".into()), None, 1, 10, 4);
        assert!(draft.add(NodeId(1), WINDOW, group));
        assert!(draft.add(NodeId(2), NodeId(1), slider));
        assert!(!draft.add(NodeId(3), NodeId(9), Node::new(Role::Button)));
        let update = draft.finish();
        assert_eq!(update.nodes[0].1.children(), &[NodeId(1)]);
        assert_eq!(update.nodes[1].1.children(), &[NodeId(2)]);
        let slider = &update.nodes[2].1;
        assert_eq!(slider.bounds(), Some(Rect::new(15.0, 21.0, 46.0, 63.0)));
        assert_eq!(slider.label(), Some("Quantity"));
        assert_eq!(slider.numeric_value(), Some(4.0));
        assert_eq!(update.focus, NodeId(2));
    }

    #[test]
    fn transfers_slider_actions_as_zinc_integers() {
        let request = ActionRequest {
            action: Action::SetValue,
            target_tree: TreeId::ROOT,
            target_node: NodeId(23),
            data: Some(ActionData::NumericValue(4.6)),
        };
        assert_eq!(
            Intent::from_request(request),
            Some(Intent {
                kind: 3,
                id: 23,
                number: 5,
                end: 0
            })
        );
    }
}
