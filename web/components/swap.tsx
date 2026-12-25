"use client"; // It looks at the old content before the new one is there.

import { Component, createRef, type ReactNode } from "react";

import { type Before, crossFade, glideHeight, type How, remember } from "@/lib/motion";
import { cn } from "@/lib/utils";

type Props = {
  /** Which content it is: when this changes, the old one leaves and the new one arrives. */
  name: string;
  children: ReactNode;
  how?: How;
  className?: string;
};

/**
 * A place whose content changes: tabs, a filtered list, a chart of another kind. A class, because only a class is told
 * of a change while the old content is still on the page.
 */
export class Swap extends Component<Props> {
  private box = createRef<HTMLDivElement>();
  private content = createRef<HTMLDivElement>();

  override getSnapshotBeforeUpdate({ name }: Props): Before | null {
    const [box, content] = [this.box.current, this.content.current];
    return name !== this.props.name && box && content ? remember(box, content) : null;
  }

  override componentDidUpdate(_: Props, __: object, before: Before | null) {
    if (before && this.box.current && this.content.current) {
      crossFade(this.box.current, this.content.current, before, this.props.how);
    }
  }

  override render() {
    const { children, className } = this.props;
    return (
      <div ref={this.box} className={cn("relative", className)}>
        <div ref={this.content}>{children}</div>
      </div>
    );
  }
}

/** A row whose parts come and go: when it gets another height, what is below it glides to its new place. */
export class Grows extends Component<{ children: ReactNode; className?: string }> {
  private box = createRef<HTMLDivElement>();

  override getSnapshotBeforeUpdate(): number {
    return this.box.current?.offsetHeight ?? 0;
  }

  override componentDidUpdate(_: object, __: object, before: number) {
    if (this.box.current) glideHeight(this.box.current, before);
  }

  override render() {
    return (
      <div ref={this.box} className={this.props.className}>
        {this.props.children}
      </div>
    );
  }
}
