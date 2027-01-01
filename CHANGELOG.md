# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Fixed

- Converting a JSON or YAML workflow with node positions no longer creates an `.ows` file that Orange cannot open.
- `ParameterForm`: a read-only check box or combo box cannot be edited and stays enabled.

## [6.0.0rc11] - 2026-12-22

### Added

- `EwoksExecutor`: execute ewoks tasks synchronously, in a thread or in a process, with Qt lifecycle signals.
- Orange widgets can execute their Ewoks task in a process pool.
- `TaskFuture.output_values`, `TaskFuture.succeeded` and `TaskFuture.task_exception`.
- `TaskFuture.request_stop` and `TaskFuture.stop_requested` to ask a task to stop (cooperative, all backends).
- `TaskFuture.abort` and `TaskFuture.aborted` to interrupt a subprocess task like Ctrl-C (forced, with cleanup).
- `TaskFuture.kill` and `TaskFuture.killed` to terminate the subprocess running a task.
- `TaskStoppedError`, `TaskAbortedError` and `TaskKilledError` raised by `TaskFuture.result`.
- `OWEwoksBaseWidget` executes the Ewoks task itself and drives the Orange progress bar.
- `OWEwoksWidgetNoThread`, `OWEwoksWidgetOneThread`, `OWEwoksWidgetOneThreadPerRun` and `OWEwoksWidgetWithTaskStack` only set class arguments.
- `OWEwoksBaseWidget.auto_execute`: allow propagating outputs downstream without triggering execution.
- `ParameterForm`: add an auto-completer for file / directory selection.
- canvas: two new "Import Ewoks workflow..." and "Export Ewoks workflow..." menus in the main window.
- canvas: add a 'Trigger' action on a link in order to trigger that specific link.
- canvas: set the desktop file name of `ewoks-canvas`.
- `execute_graph(..., no_gui=True)`: execute with the Orange workflow engine but without a GUI.
- OASYS2 support (`pip install ewoksorange[oasys2]`), next to the standard Orange packages.
- `ewoksorange_pytest_plugin`: Qt/Orange related fixtures.
- Saving a workflow in the canvas now stores requirements.
- Ewoks widgets show task errors in the widget status bar and on the canvas node.

### Changed

- `OWEwoksBaseWidget` is no longer abstract.
- `OWEwoksBaseWidget.execute_ewoks_task` returns a `TaskFuture`, or `None` when the request was dropped.
- `OWEwoksWidgetNoThread` now drives the Orange progress bar like the others.
- `ewoksorange.orange_version.ORANGE_VERSION` enum member `oasys_fork` is renamed to `latest_oasys`.
- Requires `ewokscore>=5.1.0rc5`, `pebble>=5.1`, `orange-canvas-core>=0.1.35` and `orange-widget-base>=4.22.0`.
- The `orange` extra requires `Orange3>=3.36.0`.
- Rename `add_ewoks_import_export_actions` to `patch_canvas_main_window`.

### Deprecated

- `ewoksorange.gui.concurrency.base.TaskExecutor`
- `ewoksorange.gui.concurrency.threaded.ThreadedTaskExecutor`
- `ewoksorange.gui.concurrency.queued.TaskExecutorQueue`
- `OWEwoksBaseWidget.task_succeeded`, `.task_done` and `.task_exception`: use the returned `TaskFuture` instead.
- `OWEwoksBaseWidget.task_output_changed` and `OWEwoksBaseWidget.task_output_changed_callbacks`.

### Removed

- Support for OASYS1. Use OASYS2 instead.

### Fixed

- `DeprecationWarning` from `Task.cancelled` with `ewokscore>=5.1.0rc5` (widget tests timed out with `-W error`).
- A queued task that is cancelled or requested to stop never starts.
- Orange link validity now matches the pydantic model of the task inputs.
- `ParameterForm` file system selection in Qt6 (`QDialog.exec` instead of `QDialog.exec_`).
- `ParameterForm.set_parameter_checked` blocks signals, avoiding reentrant refreshes and related test timeouts.
- Logs when `ewoksdemo` is launched without its examples.
- Store all graph attributes in OWS format.
- `ows_to_ewoks`/`ewoks_to_ows` round-trip preserves a native Orange widget's settings and distribution name.
- `ewoks_to_ows`/`ows_to_ewoks` preserve the original Ewoks node id's when possible.
- Workflow-end ewoks event now carries `error_message` on Orange engine failures.
- `OrangeCanvasHandler` can be created/destroyed repeatedly in the same process.
- `OrangeCanvasHandler.wait_widgets` checks the running state instead of `widget_is_executed`.
- Random crash on Windows at the end of a test session that uses the `ewoksorange_qtapp` fixture.
- Orange signal type of a `Dict[...]` task input/output is `dict`, with or without `Optional`.
- Orange signal type of an `Optional[Literal[...]]` or `Optional[Any]` task input/output is `object`.
- Orange signal type of a generic task input/output (`Set[...]`, `Mapping[...]`, ...) is the same with or without `Optional`.
- Fix missing outputs of native Orange widgets executed as Ewoks tasks: only the first executed widget waited for its outputs.
- Fix the crash when an Ewoks workflow with native Orange widgets is converted to OWS format without a Qt application.
- Fix the "Unexpected inputs" warning when settings of native Orange widgets are given as Ewoks task inputs.
- Saving a workflow as a Safe Copy now keeps the ewoks graph attributes (requirements and input_schema).
- Headless execution no longer blocks on the Orange security dialog enabled by orange-canvas-core>=0.2.11.

## [5.0.1] - 2026-04-17

### Fixed

- Hide `ewoksdemo` examples from the Orange canvas when the Add-on is not enabled.

## [5.0.0] - 2026-04-13

### Changed

- `ewoksorange` no longer provides widgets for the `ewokscore` demo tasks by default.
  Requires `ewoks-canvas --with-demo`.

## [4.1.0] - 2026-04-08

### Added

- Ewoks-Orange widgets can now be defined without an explicit `name` class attribute.
  When missing this attribute is set to the Ewoks task class name.

### Fixed

- Fix error reporting bug in `get_signal` and `signal_orange_to_ewoks_name`.
- Hide Ewoks task inputs/outputs from Orange propagation when hidden from Orange.
- Ewoks `Variable` summary: fall back to the Orange UI summary of the underlying value.
- Improve Orange UI for `object` and `type`.
- Added `silx[full_no_qt]` to support `silx>=3.0`.

## [4.0.0] - 2026-03-11

### Fixed

- `write_ows`: support string literals with pickle fallback.
- Pin `chardet<7` since it breaks `Orange3<=3.40.0`.
- Project migrated to https://github.com/ewoks-kit/ewoksorange.
- CI: stabilize headless Qt test runs by setting `QT_QPA_PLATFORM=offscreen`.
- `OWEwoksBaseWidget.get_default_input_value`: also take into account values defined in the Pydantic model.
- `OWEwoksBaseWidget._get_pydantic_model_default_values`: ignore values marked as `invalid_data`.

## [3.3.1] - 2026-01-28 [YANKED]

### Fixed

- Handle ewoksndreg pydantic mode use case (`Sequence`, `Dict`)

## [3.3.0] - 2026-01-22 [YANKED]

### Changed

- Improve pydantic model handling.
  - Default values defined in a task `InputModel` are now taken into account [PR 264](https://github.com/ewoks-kit/ewoksorange/pull/264).
  - Link between Orange `Input` and ewoks task Pydantic models now fully handle `Union` and `Optional` types [PR 268](https://github.com/ewoks-kit/ewoksorange/pull/268)

## [3.2.1] - 2026-01-16

### Fixed

- Fix a bug where Orange signals were not available as inputs of the `OWEwoksWidget` subclass instances.

## [3.2.0] - 2025-12-30

### Changed

- Progress bar : Adapt the code to make it available without `Orange3` or `OASYS` dependency. Only `orange-widget-base` is necessary.

### Fixed

- Progress bar : Exception raised at the initialization of a task with a progress bar.

## [3.1.1] - 2025-12-30

### Fixed

- `SignalManagerWithOutputTracking`: keep only weak reference to widgets.
- Adapt to `ewokscore>=4` test utility API change.

## [3.1.0] - 2025-11-24

## Added

- `block_signals`: accept multiple widgets.

## [3.0.2] - 2025-11-21

- Add the deprecated `ewoksorange.bindings.owwidgets.invalid_data`.
- Add the deprecated `ewoksorange.bindings.qtapp.QtEvent`.

## [3.0.1] - 2025-11-21

## Fixed

- Add the deprecated `ewoksorange.gui.parameterform.block_signals`.

## [3.0.0] - 2025-11-21

### Deprecated

- Module `ewoksorange.canvas`.
- Module `ewoksorange.registration`.
- All `ewoksorange.bindings.*` modules.
- All `ewoksorange.canvas.*` modules.

## Removed

- Module `ewoksorange.oasys_patch`.
- Module `ewoksorange.bindings.owsignals`.

## Fixed

- `ewoksorange.engine.OrangeWorkflowEngine` can be instantiated without importing Qt.

## Changed

- `OWEwoksBaseWidget.get_dynamic_input_value`: return the actual value, not the wrapper `Variable`.
- `OWEwoksBaseWidget.get_dynamic_input`: return the actual value, not the wrapper `Variable`.
- `signals`: Enhance creation of Orange Input and Output from deducing signal value data type
  from the Ewoks Task's models.

## Added

- `ewoksorange.gui.orange_utils.signals.Input` and `ewoksorange.gui.orange_utils.signals.Output`
  should be used to modify the Orange name of the signal. They accept an `ewoksname` argument
  which defaults to the attribute name in the `Inputs` and `Outputs` container classes.

## [2.1.0] - 2025-10-23

### Added

- `orangecontrib.ewoksnowidget.global_cleanup_ewoksnowidget` removes all dynamically generated widget
  declarations from the `orangecontrib.ewoksnowidget` Orange add-on. Used by pytest fixture `qtapp`.

### Fixed

- Widget classes from Ewoks tasks without Orange widget are now generated dynamically when
  opening or executing `.ows` files.

## [2.0.1] - 2025-09-22

### Fixed

- Fix type mismatch when linking `EwoksOrange` widgets to native Orange widgets
  [!319](https://github.com/ewoks-kit/ewoksorange/pull/319)
- Fix error when converting an Ewoks workflow containing native Orange widgets to OWS format
  (with `ewoks_to_ows`) [#59](https://github.com/ewoks-kit/ewoksorange/issues/59)

## [2.0.0] - 2025-07-25

### Added

- Implement the `WorkflowEngineWithSerialization` interface.
- Add an entry point to the group `ewoks.engines`.
- Add an entry point to the group `ewoks.engines.serialization.representations`.

## [1.2.0] - 2025-06-10

### Changed

- Drop support for Python 3.6 and 3.7.
- `ows_to_ewoks`: load default inputs even when the orange widget does not exist.
- `OWEwoksWidgetOneThreadPerRun`: ensure every execution result is used and not
  ignored because of a new execution.

## [1.1.0] - 2025-01-13

### Added

- PyQt6 compatibility (now used by default).

## [1.0.0] - 2024-12-25

## [0.9.0] - 2024-11-07

### Added

- Add `task_options` to `execute_graph`.

### Fixed

- `OWEwoksWidgetOneThreadPerRun`: fix `__disconnect_all_task_executors`.

## [0.8.0] - 2024-10-15

### Changed

- `OWEwoksWidgetOneThread`, `OWEwoksWidgetOneThreadPerRun`, `OWEwoksWidgetWithTaskStack`:
  new method `cancel_running_task` to cancel the current task.
- Usage with Python 3.6 and 3.7 is deprecated. These versions will not be supported by the next major release.

## [0.7.2] - 2024-06-23

### Fixed

- Support pip 24.1.

## [0.7.1] - 2024-06-14

### Fixed

- `enable_ewokstest_category` failed when called more than once.
- `qtapp` session fixture for tests failed when called more than once.

## [0.7.0] - 2024-06-05

### Changed

- Task creation exception error log when non created by an upstream signal.
- Remove deprecated `pkg_resources` usage.
- Remove support for runtime installation of Orange add-ons and replace with
  a hidden "ewokstest" widget category. This category is visible only when
  the canvas is launched with `ewoks-canvas --with-examples`.
- Provide Orange configuration of all supported Orange forks.
- Declare `orangecontrib` as an implicit namespace package.
- Provide a helper function `widget_discovery` to be used in add-ons that
  need to avoid using `pkg_resources`.

### Fixed

- `OWEwoksBaseWidget.get_default_input_value` and `OWEwoksBaseWidget.get_dynamic_input_value`.
- `OrangeCanvasHandler.wait_widgets` should raise task exception only when the workflow is finished.

## [0.6.0] - 2024-02-20

### Added

- Add `DataViewer` widget to browse and display data from files supported by silx (like silx view).

### Changed

- Fix error handling for testing widgets and Qt workflows.
- Oasys fork: fix name mapping for downstream widget clearing.

## [0.5.0] - 2024-02-06

### Changed

- Make post task execution (output changed callbacks and downstream propagation)
  equivalent for all widget types (no thread, single thread, multi thread).

## [0.4.0] - 2023-12-15

### Added

- Allow hiding inputs/outputs from the canvas when making a link.

### Fixed

- Exclude buggy orange project release from the requirement.

## [0.3.1] - 2023-10-03

### Changed

- Remove prints.

## [0.3.0] - 2023-10-03

### Changed

- `OWWidget` homogenize getting/setting values of default and dynamic inputs.

## [0.2.1] - 2023-09-18

### Fixed

- `ParameterForm` callback on value change was not called when selecting files/datasets from a dialog.

### Changed

- PyQt5 is only install with the `full` option.
- `OWWidget.get_default_input_values` accepts defaults.

## [0.1.8] - 2023-05-15

### Changed

- Remove deprecated ewokscore Task properties.

## [0.1.7] - 2023-03-31

### Changed

- Add more test utilities for projects to provide ewoks widgets.

## [0.1.6] - 2023-03-23

### Fixed

- Fix graph comparison tests.

## [0.1.5] - 2023-03-17

### Changed

- Add demo widgets.
- Fix ewoks_to_ows for orange-canvas-core>=0.1.30.

## [0.1.4] - 2023-03-09

### Changed

- Use new "engine" argument instead of the deprecated "binding".

## [0.1.3] - 2023-02-21

### Added

- Support widgets that do not derive from OWEwoksBaseWidget for headless execution.

## [0.1.2] - 2023-01-27

### Added

- `OWEwoksBaseWidget`: get default inputs with or without missing values.

### Fixed

- `ParameterForm`: fix serialization for sequences.

## [0.1.1] - 2023-01-26

### Added

- Test utility to run an ewoks task with or without the widget.

## [0.1.0] - 2022-12-03

### Added

- Bases classes for Orange Widgets natively compliant with ewoks.
  - `OWEwoksWidgetNoThread`: will execute ewoks task directly.
  - `OWEwoksWidgetOneThread`: will execute ewoks task on a thread. Refuse job is the thread is already running.
  - `OWEwoksWidgetOneThreadPerRun`: create one new thread per ewoks task to be execute.
  - `OWEwoksWidgetWithTaskStack`: has one thread to execute ewoks tasks. Work as a FIFO stack.
- Convert Orange workflows to Ewoks and vice versa.
- On-the-fly Orange add-on registration.
- Add-on setup tools.

[unreleased]: https://github.com/ewoks-kit/ewoksorange/compare/v6.0.0rc11...HEAD
[6.0.0rc11]: https://github.com/ewoks-kit/ewoksorange/compare/v5.0.1...v6.0.0rc11
[5.0.1]: https://github.com/ewoks-kit/ewoksorange/compare/v5.0.0...v5.0.1
[5.0.0]: https://github.com/ewoks-kit/ewoksorange/compare/v4.1.0...v5.0.0
[4.1.0]: https://github.com/ewoks-kit/ewoksorange/compare/v4.0.0...v4.1.0
[4.0.0]: https://github.com/ewoks-kit/ewoksorange/compare/v3.3.1...v4.0.0
[3.3.1]: https://github.com/ewoks-kit/ewoksorange/compare/v3.3.0...v3.3.1
[3.3.0]: https://github.com/ewoks-kit/ewoksorange/compare/v3.2.1...v3.3.0
[3.2.1]: https://github.com/ewoks-kit/ewoksorange/compare/v3.2.0...v3.2.1
[3.2.0]: https://github.com/ewoks-kit/ewoksorange/compare/v3.1.1...v3.2.0
[3.1.1]: https://github.com/ewoks-kit/ewoksorange/compare/v3.1.0...v3.1.1
[3.1.0]: https://github.com/ewoks-kit/ewoksorange/compare/v3.0.2...v3.1.0
[3.0.2]: https://github.com/ewoks-kit/ewoksorange/compare/v3.0.1...v3.0.2
[3.0.1]: https://github.com/ewoks-kit/ewoksorange/compare/v3.0.0...v3.0.1
[3.0.0]: https://github.com/ewoks-kit/ewoksorange/compare/v2.1.0...v3.0.0
[2.1.0]: https://github.com/ewoks-kit/ewoksorange/compare/v2.0.1...v2.1.0
[2.0.1]: https://github.com/ewoks-kit/ewoksorange/compare/v2.0.0...v2.0.1
[2.0.0]: https://github.com/ewoks-kit/ewoksorange/compare/v1.2.0...v2.0.0
[1.2.0]: https://github.com/ewoks-kit/ewoksorange/compare/v1.1.0...v1.2.0
[1.1.0]: https://github.com/ewoks-kit/ewoksorange/compare/v1.0.0...v1.1.0
[1.0.0]: https://github.com/ewoks-kit/ewoksorange/compare/v0.9.0...v1.0.0
[0.9.0]: https://github.com/ewoks-kit/ewoksorange/compare/v0.8.0...v0.9.0
[0.8.0]: https://github.com/ewoks-kit/ewoksorange/compare/v0.7.2...v0.8.0
[0.7.2]: https://github.com/ewoks-kit/ewoksorange/compare/v0.7.1...v0.7.2
[0.7.1]: https://github.com/ewoks-kit/ewoksorange/compare/v0.7.0...v0.7.1
[0.7.0]: https://github.com/ewoks-kit/ewoksorange/compare/v0.6.0...v0.7.0
[0.6.0]: https://github.com/ewoks-kit/ewoksorange/compare/v0.5.0...v0.6.0
[0.5.0]: https://github.com/ewoks-kit/ewoksorange/compare/v0.4.0...v0.5.0
[0.4.0]: https://github.com/ewoks-kit/ewoksorange/compare/v0.3.1...v0.4.0
[0.3.1]: https://github.com/ewoks-kit/ewoksorange/compare/v0.3.0...v0.3.1
[0.3.0]: https://github.com/ewoks-kit/ewoksorange/compare/v0.2.1...v0.3.0
[0.2.1]: https://github.com/ewoks-kit/ewoksorange/compare/v0.2.0...v0.2.1
[0.2.0]: https://github.com/ewoks-kit/ewoksorange/compare/v0.1.8...v0.2.0
[0.1.8]: https://github.com/ewoks-kit/ewoksorange/compare/v0.1.7...v0.1.8
[0.1.7]: https://github.com/ewoks-kit/ewoksorange/compare/v0.1.6...v0.1.7
[0.1.6]: https://github.com/ewoks-kit/ewoksorange/compare/v0.1.5...v0.1.6
[0.1.5]: https://github.com/ewoks-kit/ewoksorange/compare/v0.1.4...v0.1.5
[0.1.4]: https://github.com/ewoks-kit/ewoksorange/compare/v0.1.3...v0.1.4
[0.1.3]: https://github.com/ewoks-kit/ewoksorange/compare/v0.1.2...v0.1.3
[0.1.2]: https://github.com/ewoks-kit/ewoksorange/compare/v0.1.1...v0.1.2
[0.1.1]: https://github.com/ewoks-kit/ewoksorange/compare/v0.1.0...v0.1.1
[0.1.0]: https://github.com/ewoks-kit/ewoksorange/releases/tag/v0.1.0
