// BobBot - Model Context Protocol AI Tool for Unreal Engine

#pragma once

#include "CoreMinimal.h"
#include "Widgets/SCompoundWidget.h"
#include "Widgets/DeclarativeSyntaxSupport.h"
#include "BobBotChatController.h"

/**
 * Chat tab — displays message history, input area, send/stop buttons, thinking indicator.
 * Subscribes to FBobBotChatController delegates for reactive updates.
 */
class SBobBotChatTab : public SCompoundWidget
{
public:
	SLATE_BEGIN_ARGS(SBobBotChatTab) {}
		SLATE_ARGUMENT(FBobBotChatController*, Controller)
	SLATE_END_ARGS()

	void Construct(const FArguments& InArgs);

	//~ SWidget
	virtual void Tick(const FGeometry& AllottedGeometry, const double InCurrentTime, const float InDeltaTime) override;

private:
	FBobBotChatController* Controller = nullptr;

	// -- Widget state --
	TSharedPtr<class SScrollBox> ChatScrollBox;
	TSharedPtr<class SMultiLineEditableTextBox> CommandInput;
	TSharedPtr<class SVerticalBox> ChatMessagesBox;
	TSharedPtr<class STextBlock> ThinkingTextBlock;
	TSharedPtr<class SButton> SendButton;
	TSharedPtr<class SButton> StopButton;
	TSharedPtr<class SVerticalBox> ChatListBox;
	bool bWasThinking = false;

	// Sticky bottom. A single ScrollToEnd() after adding a message lands short:
	// the new widget wraps its text against a width it only learns on the next
	// layout pass, so the content grows one frame after the scroll resolved.
	// Re-issuing it every tick while pinned is what keeps the newest message in
	// view. The user scrolling up releases the pin; scrolling back down takes it.
	bool bStickToBottom = true;

	// -- Chat header --
	FText GetChatHeaderText() const;
	FText GetCostHeaderText() const;
	FSlateColor GetCostHeaderColor() const;
	FText GetContextHeaderText() const;
	FSlateColor GetContextHeaderColor() const;
	EVisibility GetContextVisibility() const;

	// -- Send button state --
	bool IsSendEnabled() const;

	// -- Actions --
	FReply OnSendClicked();
	FReply OnClearChatClicked();
	FReply OnStopClicked();

	// -- Construct() section builders --
	TSharedRef<SWidget> BuildHeaderBar();
	TSharedRef<SWidget> BuildContextBar();
	TSharedRef<SWidget> BuildInputArea();
	TSharedRef<SWidget> BuildPermissionDropdown();
	TSharedRef<SWidget> BuildModelDropdown();
	TSharedRef<SWidget> BuildSettingsPopover();

	// -- Message widget builders (static) --
	static TSharedRef<SWidget> BuildChatMessageWidget(const FBobBotChatMessage& Msg);
	static TSharedRef<SWidget> BuildMessageContentWidget(const FString& Content, FBobBotChatMessage::ESender Sender);
	static void AddCodeBlockWidget(SVerticalBox& ContentBox, const FString& Text);
	static void AddProseWidget(SVerticalBox& ContentBox, const FString& Text);
	static TSharedRef<SWidget> BuildToolCallWidget(const FBobBotChatMessage& Msg);
	static TSharedRef<SWidget> BuildSubagentWidget(const FBobBotChatMessage& Msg);

	// -- Rebuild / update --
	void RebuildChatMessages();
	void RebuildChatList();
	void UpdateThinkingIndicator();

	// -- Scrolling --
	void HandleUserScrolled(float ScrollOffset);

	// -- Delegate handlers --
	void OnMessageAdded(const FBobBotChatMessage& Msg);
	void OnMessageUpdated(int32 MessageIndex);
	void OnHistoryCleared();
	void OnApprovalChanged();
	void OnThinkingChanged();

	// -- Quickstart chips --
	bool ShouldShowQuickstartChips() const;
	TSharedRef<SWidget> BuildQuickstartChip(const FText& Label, const FString& Message);

	// -- Image preview --
	static FString ExtractImagePath(const FString& Text);
	static TSharedRef<SWidget> BuildInlineImageWidget(const FString& ImagePath);
};
