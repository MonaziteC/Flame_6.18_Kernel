# SPDX-License-Identifier: BSD-3-Clause
# Loaded by prepare.py after exact baseline pins and initial transforms.
p='v4l2/V4L2Decoder.cpp'
once(p,'    mWeakThis = mWeakThisFactory.GetWeakPtr();\n    return ok;','    mWeakThis = mWeakThisFactory.GetWeakPtr();\n    mCloseFailed |= !ok;\n    return ok;')
once(p,'void V4L2Decoder::onError() {','''bool V4L2Decoder::stop() {
    // Intentional caller stop returns outstanding requests to the component
    // without fabricating successful work or retrying failed hardware teardown.
    const bool ok = closeSession();
    cancelRequests(DecodeStatus::kAborted);
    mState = ok && !mCloseFailed ? State::Idle : State::Error;
    return ok && !mCloseFailed;
}
void V4L2Decoder::onError() {''')
p='v4l2/include/v4l2_codec2/v4l2/V4L2Decoder.h'
once(p,'    void flush() override;','    void flush() override;\n    bool stop() override;')
once(p,'    bool mDrainQueued = false;', '    bool mCloseFailed = false; // sticky through error/stop; do not hide failed END\n    bool mDrainQueued = false;')
p='components/include/v4l2_codec2/components/VideoDecoder.h'
once(p,'    virtual void flush() = 0;','    virtual void flush() = 0;\n    virtual bool stop() = 0; // real close/explicit teardown status, no retry')
p='v4l2/V4L2Device.cpp'
once(p,'    void* getPlaneMapping(const size_t plane);\n    size_t getMemoryUsage() const;','    void* getPlaneMapping(const size_t plane);\n    bool unmapPlanes();\n    size_t getMemoryUsage() const;')
once(p,'''V4L2Buffer::~V4L2Buffer() {
    if (mV4l2Buffer.memory == V4L2_MEMORY_MMAP) {
        for (size_t i = 0; i < mPlaneMappings.size(); i++) {
            if (mPlaneMappings[i] != nullptr) {
                mDevice->munmap(mPlaneMappings[i], mV4l2Buffer.m.planes[i].length);
            }
        }
    }
}''','''V4L2Buffer::~V4L2Buffer() {
    unmapPlanes(); // best effort only; explicit healthy path checks result first
}

bool V4L2Buffer::unmapPlanes() {
    bool ok=true;
    if (mV4l2Buffer.memory == V4L2_MEMORY_MMAP) {
        for (size_t i = 0; i < mPlaneMappings.size(); ++i) {
            if (mPlaneMappings[i] != nullptr) {
                if (mDevice->munmap(mPlaneMappings[i], mV4l2Buffer.m.planes[i].length))
                    mPlaneMappings[i]=nullptr;
                else ok=false;
            }
        }
    }
    return ok;
}''')
once(p,'''    if (!reqbufs.count || reqbufs.count > 32) {
        reqbufs.count = 0;
        mDevice->ioctl(VIDIOC_REQBUFS, &reqbufs);
        return 0;
    }''','''    if (!reqbufs.count || reqbufs.count > 32) {
        // In MMAP mode keep bookkeeping for staged close rather than issue
        // REQBUFS(0) while the other queue may still be streaming.
        if (reqbufs.count && memory == V4L2_MEMORY_MMAP)
            mFreeBuffers = new V4L2BuffersList();
        else if (reqbufs.count) {
            reqbufs.count = 0;
            mDevice->ioctl(VIDIOC_REQBUFS, &reqbufs);
        }
        return 0;
    }''')
once(p,'''        if (!buffer) {
            deallocateBuffers();

            return 0;
        }''','''        if (!buffer) {
            // MMAP decoder closes both queues in order on partial QUERYBUF.
            if (memory != V4L2_MEMORY_MMAP) deallocateBuffers();
            return 0;
        }''')
once(p,'bool V4L2Queue::deallocateBuffers() {','''bool V4L2Queue::unmapMmapBuffersForRelease() {
    DCHECK_CALLED_ON_VALID_SEQUENCE(mSequenceChecker);
    if (!mFreeBuffers && mBuffers.empty()) return true;
    if (mMemory != V4L2_MEMORY_MMAP || isStreaming() || !mQueuedBuffers.empty() ||
        !mFreeBuffers || mFreeBuffers->size() != mBuffers.size()) return false;
    // No outstanding client reference may touch these mappings after unmap.
    mWeakThisFactory.InvalidateWeakPtrs();
    bool ok=true;
    for (const auto& buffer : mBuffers) ok=buffer->unmapPlanes() && ok;
    return ok;
}

bool V4L2Queue::deallocateBuffers() {''')
# V4L2Buffer destructor never retries firmware; explicit healthy path checks local unmap result.
once(p,'''void V4L2Device::munmap(void* addr, unsigned int len) {
    ::munmap(addr, len);
}''','''bool V4L2Device::munmap(void* addr, unsigned int len) {
    if (::munmap(addr, len) == 0) return true;
    ALOGE("MMAP release munmap failed errno=%d",errno);
    return false;
}''')
p='v4l2/include/v4l2_codec2/v4l2/V4L2Device.h'
once(p,'    bool deallocateBuffers();','    bool deallocateBuffers();\n    bool unmapMmapBuffersForRelease(); // only after both queues stopped')
once(p,'    void munmap(void* addr, unsigned int len);','    bool munmap(void* addr, unsigned int len);')
p='components/include/v4l2_codec2/components/DecodeComponent.h'
once(p,'    void stopTask();\n    void releaseTask();','    void stopTask(c2_status_t* status);\n    void releaseTask(c2_status_t* status);')
once(p,'    void queueTask(std::unique_ptr<C2Work> work);','    void queueTask(std::unique_ptr<C2Work> work);\n    void queuePostedWork(std::shared_ptr<std::unique_ptr<C2Work>> work);')
p='components/DecodeComponent.cpp'
once(p,'''                                     ::base::BindOnce(&DecodeComponent::releaseTask, mWeakThis));
        mDecoderThread.Stop();
    }
    ALOGV''','''                                     ::base::BindOnce(&DecodeComponent::releaseTask, mWeakThis,
                                                      static_cast<c2_status_t*>(nullptr)));
        mDecoderThread.Stop();
    }
    ALOGV''')
once(p,'''    if (mDecoderThread.IsRunning()) {
        mDecoderTaskRunner->PostTask(FROM_HERE,
                                     ::base::BindOnce(&DecodeComponent::stopTask, mWeakThis));
        mDecoderThread.Stop();
        mDecoderTaskRunner = nullptr;
    }

    mComponentState.store(ComponentState::STOPPED);
    return C2_OK;
}

void DecodeComponent::stopTask() {
    ATRACE_CALL();
    ALOGV("%s()", __func__);
    ALOG_ASSERT(mDecoderTaskRunner->RunsTasksInCurrentSequence());

    reportAbandonedWorks();
    mIsDraining = false;

    releaseTask();
}''','''    c2_status_t status=C2_OK;
    if (mDecoderThread.IsRunning()) {
        status=C2_CORRUPTED;
        if (!mDecoderTaskRunner->PostTask(FROM_HERE,
                ::base::BindOnce(&DecodeComponent::stopTask, mWeakThis,
                                 ::base::Unretained(&status)))) return C2_CORRUPTED;
        mDecoderThread.Stop(); // join posted teardown before stack status lifetime ends
        mDecoderTaskRunner = nullptr;
    }

    mComponentState.store(ComponentState::STOPPED);
    return status;
}

void DecodeComponent::stopTask(c2_status_t* status) {
    ATRACE_CALL();
    ALOGV("%s()", __func__);
    ALOG_ASSERT(mDecoderTaskRunner->RunsTasksInCurrentSequence());
    releaseTask(status);
}''')
once(p,'''    if (mDecoderThread.IsRunning()) {
        mDecoderTaskRunner->PostTask(FROM_HERE,
                                     ::base::BindOnce(&DecodeComponent::releaseTask, mWeakThis));
        mDecoderThread.Stop();
        mDecoderTaskRunner = nullptr;
    }

    mComponentState.store(ComponentState::RELEASED);
    return C2_OK;
}

void DecodeComponent::releaseTask() {
    ATRACE_CALL();
    ALOGV("%s()", __func__);
    ALOG_ASSERT(mDecoderTaskRunner->RunsTasksInCurrentSequence());

    mWeakThisFactory.InvalidateWeakPtrs();
    mDecoder = nullptr;
}''','''    c2_status_t status=C2_OK;
    if (mDecoderThread.IsRunning()) {
        status=C2_CORRUPTED;
        if (!mDecoderTaskRunner->PostTask(FROM_HERE,
                ::base::BindOnce(&DecodeComponent::releaseTask, mWeakThis,
                                 ::base::Unretained(&status)))) return C2_CORRUPTED;
        mDecoderThread.Stop();
        mDecoderTaskRunner = nullptr;
    }

    mComponentState.store(ComponentState::RELEASED);
    return status;
}

void DecodeComponent::releaseTask(c2_status_t* status) {
    ATRACE_CALL();
    ALOGV("%s()", __func__);
    ALOG_ASSERT(mDecoderTaskRunner->RunsTasksInCurrentSequence());

    const bool ok = !mDecoder || mDecoder->stop();
    reportAbandonedWorks();
    mIsDraining = false;
    mEosRequiresFrame = false;
    mWeakThisFactory.InvalidateWeakPtrs();
    mDecoder = nullptr;
    if (status) *status=ok?C2_OK:C2_CORRUPTED;
}''')
once(p,'''    ALOGV("%s()", __func__);

    auto currentState = mComponentState.load();
    if (currentState == ComponentState::RELEASED ||''','''    ALOGV("%s()", __func__);
    std::unique_lock<std::mutex> lifecycle(mStartStopLock,std::defer_lock);
    if (mayBlock==C2_MAY_BLOCK) lifecycle.lock();
    else if (!lifecycle.try_lock()) return C2_BLOCKING;

    auto currentState = mComponentState.load();
    if (currentState == ComponentState::RELEASED ||''')
once(p,'''    mDecoderTaskRunner->PostTask(
            FROM_HERE, ::base::Bind(&DecodeComponent::setListenerTask, mWeakThis, listener, &done));
    done.Wait();''','''    if (!mDecoderTaskRunner->PostTask(
            FROM_HERE, ::base::BindOnce(&DecodeComponent::setListenerTask, mWeakThis, listener,
                                        ::base::Unretained(&done)))) return C2_CORRUPTED;
    // Lifecycle lock prevents stop/release invalidating the accepted task.
    done.Wait();''')
once(p,'''c2_status_t DecodeComponent::queue_nb(std::list<std::unique_ptr<C2Work>>* const items) {
    ALOGV("%s()", __func__);

    auto currentState''','''c2_status_t DecodeComponent::queue_nb(std::list<std::unique_ptr<C2Work>>* const items) {
    ALOGV("%s()", __func__);
    std::unique_lock<std::mutex> lifecycle(mStartStopLock,std::try_to_lock);
    if (!lifecycle.owns_lock()) return C2_BAD_STATE;
    if (!items) return C2_BAD_VALUE;

    auto currentState''')
once(p,'''    while (!items->empty()) {
        if (ATRACE_ENABLED()) {''','''    while (!items->empty()) {
        if (!items->front()) return C2_BAD_VALUE;
        if (ATRACE_ENABLED()) {''')
once(p,'''        mDecoderTaskRunner->PostTask(FROM_HERE,
                                     ::base::BindOnce(&DecodeComponent::queueTask, mWeakThis,
                                                      std::move(items->front())));
        items->pop_front();''','''        // Retain ownership until PostTask accepts the work. A rejected task
        // must not silently destroy the client's work or claim C2_OK.
        auto holder=std::make_shared<std::unique_ptr<C2Work>>(std::move(items->front()));
        if (!mDecoderTaskRunner->PostTask(FROM_HERE,
                ::base::BindOnce(&DecodeComponent::queuePostedWork, mWeakThis, holder))) {
            items->front()=std::move(*holder);
            if (ATRACE_ENABLED()) {
                const std::string label=::base::StringPrintf("#%u C2Work",mDebugStreamId);
                ATRACE_ASYNC_END(label.c_str(),items->front()->input.ordinal.frameIndex.peekull());
            }
            return C2_CORRUPTED;
        }
        items->pop_front();''')
once(p,'void DecodeComponent::queueTask(std::unique_ptr<C2Work> work) {','''void DecodeComponent::queuePostedWork(std::shared_ptr<std::unique_ptr<C2Work>> work) {
    queueTask(std::move(*work));
}

void DecodeComponent::queueTask(std::unique_ptr<C2Work> work) {''')
once(p,'''    auto currentState = mComponentState.load();
    if (currentState != ComponentState::RUNNING) {
        ALOGE("Could not flush''','''    std::unique_lock<std::mutex> lifecycle(mStartStopLock,std::try_to_lock);
    if (!lifecycle.owns_lock()) return C2_BAD_STATE;
    auto currentState = mComponentState.load();
    if (currentState != ComponentState::RUNNING) {
        ALOGE("Could not flush''')
once(p,'''    mDecoderTaskRunner->PostTask(FROM_HERE,
                                 ::base::BindOnce(&DecodeComponent::flushTask, mWeakThis));
    return C2_OK;''','''    return mDecoderTaskRunner->PostTask(FROM_HERE,
            ::base::BindOnce(&DecodeComponent::flushTask, mWeakThis))?C2_OK:C2_CORRUPTED;''')
once(p,'''    auto currentState = mComponentState.load();
    if (currentState != ComponentState::RUNNING) {
        ALOGE("Could not drain''','''    std::unique_lock<std::mutex> lifecycle(mStartStopLock,std::try_to_lock);
    if (!lifecycle.owns_lock()) return C2_BAD_STATE;
    auto currentState = mComponentState.load();
    if (currentState != ComponentState::RUNNING) {
        ALOGE("Could not drain''')
once(p,'''        mDecoderTaskRunner->PostTask(FROM_HERE,
                                     ::base::BindOnce(&DecodeComponent::drainTask, mWeakThis));
        return C2_OK;''','''        return mDecoderTaskRunner->PostTask(FROM_HERE,
                ::base::BindOnce(&DecodeComponent::drainTask, mWeakThis))?C2_OK:C2_CORRUPTED;''')
